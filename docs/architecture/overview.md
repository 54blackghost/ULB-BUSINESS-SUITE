# Architecture de ULB Core

## 1. Les trois niveaux

```mermaid
flowchart TB
    subgraph Suite["ULB Business Suite — portail (apps/web)"]
        UI[Dashboard · Équipe · Applications · Abonnement]
    end
    subgraph Core["ULB Core — API Django (apps/backend)"]
        ID[identity] --- AC[access / RBAC]
        AC --- ORG[organizations]
        ORG --- MOD[modules_registry]
        MOD --- SUB[subscriptions]
        AUD[audit] --- EVT[events / outbox]
        NOT[notifications]
    end
    subgraph FX["Logiciels FX (à venir, même backend)"]
        A[AdsFX] & S[SendFX] & T[TeamBox] & R[RelanceFX] & B[BillFX] & C[CountFX] & ST[ScreenTimeFX]
    end
    Clerk[(Clerk — identité)]
    DB[(PostgreSQL)]
    UI -- "HTTPS + Bearer JWT" --> Core
    UI -- "connexion / session" --> Clerk
    Core -- "JWKS (clés publiques)" --> Clerk
    Clerk -- "webhooks signés" --> Core
    Core --> DB
    FX -. "s'appuient sur" .-> Core
```

## 2. Monolithe modulaire

Un seul backend Django, découpé en **domaines** indépendants (`apps/backend/apps/*`). Chaque domaine possède :

| Fichier | Rôle |
|---|---|
| `models.py` | Données et contraintes d'intégrité (base de données) |
| `services.py` | **Toutes les règles métier.** Seul endroit qui modifie les données |
| `serializers.py` | Validation stricte des entrées, forme des sorties |
| `views.py` | Fines : contrôle d'accès → service → réponse |
| `urls.py` | Routes du domaine |
| `handlers.py` | Réactions aux événements d'autres domaines (optionnel) |
| `admin.py` | Administration interne ULB |

**Règle de dépendance** : un domaine n'appelle un autre domaine que via ses `services` ou via un **événement**. Les vues ne contiennent jamais de logique métier.

Domaines des logiciels FX livrés (détails : [docs/modules](../modules/README.md)) :

| Domaine | Rôle | Dépend de |
|---|---|---|
| `contacts` | Référentiel clients partagé | Core |
| `relancefx` | CRM (pipeline, opportunités, relances) | Core, contacts |
| `teambox` | Boîte de réception partagée | Core, contacts · réagit aux événements RelanceFX |
| `billfx` | Facturation (devis, factures, avoirs, paiements) | Core, contacts · réagit à `lead.converted` |
| `countfx` | Comptabilité (écritures, dépenses, états, export) | Core · réagit aux événements BillFX et à `module.activated` |
| `screentimefx` | Tâches et temps déclarés (projets, Kanban, minuteur, rapports) | Core · réagit à `member.removed` |

Un logiciel n'importe jamais les modèles d'un autre logiciel ; les références croisées sont des UUID revérifiés.

## 3. Cycle d'une requête

```mermaid
sequenceDiagram
    participant W as Frontend
    participant C as Clerk
    participant M as Middlewares
    participant A as ClerkJWTAuthentication
    participant P as OrganizationPermission
    participant S as Service
    participant D as PostgreSQL
    W->>C: getToken() (session courte, auto-rafraîchie)
    W->>M: GET /api/v1/organizations/{id}/members/ + Bearer
    M->>M: X-Request-ID, en-têtes de sécurité, CORS
    M->>A: vérification RS256 / kid / iss / exp / nbf / azp
    A->>D: utilisateur local (provisioning si absent)
    A->>P: adhésion ACTIVE à {id} ? sinon 404
    P->>P: permission "members.view" dans le rôle ? sinon 403
    P->>S: request.organization, request.membership
    S->>D: requêtes TOUJOURS filtrées par organisation (transaction)
    S-->>W: JSON (ou erreur au format uniforme)
```

Chaque requête est une **transaction** (`ATOMIC_REQUESTS`) : données métier, journal d'audit et événements outbox sont validés ou annulés ensemble.

## 4. Multi-tenant

- Une base, un schéma partagé, une clé `organization` sur toute donnée d'entreprise.
- Le seul point d'entrée vers une organisation est [OrganizationPermission](../../apps/backend/apps/access/permissions.py) : il lit l'id **dans l'URL uniquement**, vérifie l'adhésion active et la permission, puis expose `request.organization`.
- Les vues filtrent toujours par `request.organization` ; un identifiant de ressource d'une autre organisation donne **404**.
- Les tests [test_tenant_isolation.py](../../apps/backend/tests/test_tenant_isolation.py) attaquent **chaque** route scoped par organisation.
- PostgreSQL Row-Level Security : prévu comme seconde barrière (voir [ADR-005](decisions/ADR-005-rls-differe.md)).

## 5. Bus d'événements (Transactional Outbox)

```
service ──(même transaction)──► table outbox_events ──► process_outbox ──► handlers abonnés
```

- `publish("member.invited", {...}, organization_id=...)` écrit l'événement dans la transaction courante : jamais d'événement « fantôme » si la transaction échoue, jamais d'événement perdu si elle réussit.
- `@subscriber("user.deleted")` dans le `handlers.py` d'un domaine.
- Traitement : automatiquement après commit en dev (`OUTBOX_PROCESS_ON_COMMIT`), sinon `python manage.py process_outbox --loop` (remplaçable par Celery plus tard sans toucher aux domaines).
- Livraison *au moins une fois*, avec reprises et backoff exponentiel : les handlers doivent être idempotents.

Événements émis aujourd'hui :

| Domaine | Événements |
|---|---|
| Core | `user.created`, `user.deleted`, `organization.created`, `organization.deactivated`, `member.invited`, `member.joined`, `member.removed`, `module.activated`, `module.deactivated`, `subscription.changed` |
| Contacts | `contact.created`, `contact.updated` |
| RelanceFX | `lead.created`, `lead.stage_changed`, `lead.converted`, `lead.lost` |
| TeamBox | `conversation.received`, `message.sent`, `conversation.closed` |
| BillFX | `quote.created`, `quote.sent`, `quote.accepted`, `quote.declined`, `invoice.drafted`, `invoice.created`, `invoice.paid`, `invoice.cancelled`, `credit_note.issued`, `payment.confirmed`, `payment.voided` |
| CountFX | `expense.recorded` |
| ScreenTimeFX | `project.created`, `task.created`, `task.completed`, `time.logged` |

Abonnements inter-domaines : RelanceFX ← `module.activated` (pipeline par défaut) ; TeamBox ← `lead.created`, `lead.converted` (liaison conversation ↔ opportunité) ; BillFX ← `lead.converted` (devis brouillon) ; CountFX ← `invoice.created`, `credit_note.issued`, `payment.confirmed`, `payment.voided` (écritures automatiques, idempotentes) et `module.activated` (plan comptable + rattrapage de l'historique BillFX, [ADR-009](decisions/ADR-009-comptabilite-ecritures-definitives.md)) ; ScreenTimeFX ← `member.removed` (retrait des projets, tâches libérées, temps conservés). Voir [ADR-007](decisions/ADR-007-contacts-partages-et-couplage-par-evenements.md).

## 6. Modèle de données

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : belongs
    ORGANIZATION ||--o{ MEMBERSHIP : contains
    ROLE ||--o{ MEMBERSHIP : assigned
    ROLE ||--o{ ROLE_PERMISSION : grants
    PERMISSION ||--o{ ROLE_PERMISSION : defines
    ORGANIZATION ||--o{ ROLE : "rôles personnalisés"
    ORGANIZATION ||--o{ INVITATION : sends
    ORGANIZATION ||--o{ SUBSCRIPTION : owns
    PLAN ||--o{ SUBSCRIPTION : defines
    PLAN ||--o{ PLAN_MODULE : includes
    MODULE ||--o{ PLAN_MODULE : available_in
    ORGANIZATION ||--o{ ORGANIZATION_MODULE : activates
    MODULE ||--o{ ORGANIZATION_MODULE : selected
    SUBSCRIPTION ||--o{ SUBSCRIPTION_INVOICE : bills
    SUBSCRIPTION_INVOICE ||--o{ PAYMENT : settles
    ORGANIZATION ||--o{ AUDIT_LOG : records
    USER ||--o{ NOTIFICATION : receives
    ORGANIZATION ||--o{ CONTACT : owns
    CONTACT ||--o{ LEAD : "RelanceFX"
    PIPELINE_STAGE ||--o{ LEAD : groups
    LEAD ||--o{ FOLLOW_UP : schedules
    LEAD ||--o{ LEAD_ACTIVITY : logs
    CONTACT ||--o{ CONVERSATION : "TeamBox"
    CONVERSATION ||--o{ MESSAGE : contains
```

Contraintes garanties **par la base** (pas seulement par le code) :

| Contrainte | Table |
|---|---|
| Une seule adhésion par (organisation, utilisateur) | `memberships` |
| Une seule invitation en attente par (organisation, email) | `invitations` |
| Une seule souscription vivante par organisation | `subscriptions` |
| Un paiement fournisseur enregistré une seule fois | `payments` |
| Un webhook traité une seule fois | `processed_webhooks` |
| Slug de rôle unique par organisation ; rôle système sans organisation | `roles` |

Les factures d'abonnement ULB (`subscription_invoices`) sont un domaine **distinct** des futures factures BillFX.

## 7. Frontend

- `ClerkProvider` → `QueryClientProvider` → `ApiProvider` (client HTTP authentifié) → `OrganizationProvider` (organisation active + permissions pour l'UI).
- Les permissions côté frontend **ne servent qu'à l'affichage** ; la sécurité est entièrement côté serveur.
- Données serveur via TanStack Query, clés préfixées `['org', orgId, ...]` : changer d'organisation purge le cache de la précédente.
- Pages chargées à la demande (code splitting).
- Section « Mes logiciels » du menu : seuls les logiciels **actifs, couverts par l'offre et autorisés au rôle** y apparaissent ; chaque écran de logiciel est enveloppé dans `ModuleGate`.

Détails : [guide frontend](../guides/frontend.md).
