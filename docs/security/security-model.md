# Modèle de sécurité de ULB Core

ULB Core héberge des données commerciales et financières d'entreprises. Principe directeur : **défense en profondeur, fermé par défaut, le serveur ne fait jamais confiance au client.**

Chaque contrôle ci-dessous est implémenté **et testé** (référence du test entre parenthèses).

## 1. Authentification (Clerk)

Clerk gère l'identité (mots de passe, Google, MFA, vérification email, sessions). Django ne voit jamais un mot de passe utilisateur.

Vérification de chaque token — [apps/identity/clerk.py](../../apps/backend/apps/identity/clerk.py) :

| Contrôle | Attaque bloquée |
|---|---|
| Algorithme imposé `RS256` | `alg: none`, confusion HS256/RS256 (`test_alg_none…`, `test_hs256_algorithm_confusion…`) |
| Clé choisie par `kid` dans le JWKS officiel | Token signé par une autre clé (`test_token_signed_by_another_key…`) |
| Signature vérifiée | Payload modifié (`test_tampered_payload…`) |
| `iss` = instance Clerk configurée | Token d'une autre instance Clerk |
| `exp`, `nbf`, `iat` obligatoires (tolérance 5 s) | Token expiré / pas encore valide |
| `azp` dans la liste blanche des origines | Token obtenu par un site tiers sur la même instance |
| `sub` au format Clerk | Sujet arbitraire |
| Longueur max 8 Ko | Déni de service par token géant |
| JWKS en cache, rechargement limité à 1 / 30 s pour un `kid` inconnu | Amplification de requêtes vers Clerk |
| Compte désactivé → 401 | Utilisateur supprimé |

Le client ne reçoit qu'un message générique ; la raison précise du rejet reste dans les logs serveur.

L'API n'utilise **aucun cookie** : authentification exclusivement par en-tête `Authorization: Bearer`. Il n'y a donc pas de surface CSRF sur l'API (`CORS_ALLOW_CREDENTIALS = False`, `credentials: 'omit'` côté client).

### Double authentification (2FA)

La preuve du second facteur est lue dans le token signé (claim `fva`) ; un token sans `fva` exploitable vaut « pas de 2FA ». La 2FA est obligatoire pour la console ULB. Elle peut être imposée par organisation (`require_mfa`, Owner uniquement) ou à toute la plateforme (`MFA_REQUIRED_FOR_ALL`). Les actions sensibles exigent une re-vérification récente (fenêtre Clerk `useReverification`). Détails : [mfa.md](mfa.md).

## 2. Webhooks Clerk

[apps/identity/webhooks.py](../../apps/backend/apps/identity/webhooks.py) — `test_webhooks.py`

- Signature HMAC-SHA256 (format Svix) comparée **en temps constant**.
- Horodatage à ±5 min : un webhook capturé ne peut pas être rejoué plus tard.
- Déduplication par `svix-id` en base (contrainte unique) : idempotence garantie.
- Mises à jour hors d'ordre ignorées grâce à `updated_at` Clerk.
- `user.deleted` : désactivation, effacement des données personnelles, suspension immédiate de toutes les adhésions.

## 3. Autorisation et isolation multi-tenant

[apps/access/permissions.py](../../apps/backend/apps/access/permissions.py) — `test_tenant_isolation.py`, `test_rbac.py`

1. Toute route `/organizations/{id}/…` passe par `OrganizationPermission`.
2. L'organisation est lue **uniquement dans l'URL**, puis l'adhésion **active** à une organisation **active** est vérifiée en base. Absente → **404** (on ne confirme pas l'existence d'une entreprise).
3. La vue déclare explicitement la permission exigée par méthode HTTP. **Une vue sans politique est refusée** (fermé par défaut).
4. Toute requête de données est filtrée par `request.organization`.
5. **Logiciels FX** : une vue peut déclarer `required_module` ; l'accès exige que le logiciel soit **activé** et couvert par un **abonnement vivant** (essai expiré ⇒ blocage immédiat) → sinon `403 module_inactive`. Contrôle effectué après l'adhésion (un non-membre reçoit toujours 404) et avant la permission.
6. **Visibilité intra-organisation** (RelanceFX, TeamBox, BillFX) : sans `*.view_all`, le *queryset* de base ne contient que les ressources de l'utilisateur (opportunités dont il est responsable ; conversations qui lui sont assignées ou non assignées). Une ressource hors de ce périmètre renvoie **404**, y compris pour la modifier ou la déplacer.
7. **Références dans le corps des requêtes** (`contact_id`, `stage_id`, `owner_id`, `assigned_to_id`, `source_reference`) : toujours résolues **dans l'organisation courante** ; un responsable doit être membre actif disposant de la permission de lecture du logiciel. Les handlers d'événements revérifient l'organisation avant de lier deux ressources.
8. **Assignation** : un utilisateur sans `relancefx.view_all` / `teambox.assign` / `billfx.view_all` ne peut assigner qu'à lui-même (`403 assign_forbidden`).
9. **Intégrité financière** (BillFX, [ADR-008](../architecture/decisions/ADR-008-facturation-immuable.md)) : montants, statuts et numéros calculés par le serveur uniquement ; facture émise immuable (avoir obligatoire) ; numérotation sans trou sous verrou ; encaissements verrouillés et plafonnés au reste dû ; paiements jamais supprimés (annulation motivée) ; émission, annulation et paiements audités ; séparation des tâches (le rôle Sales ne peut ni encaisser ni annuler).
10. **Intégrité comptable** (CountFX, [ADR-009](../architecture/decisions/ADR-009-comptabilite-ecritures-definitives.md)) : écriture validée définitive (API et admin), correction uniquement par contre-passation soumise à `countfx.reverse` ; équilibre débit = crédit vérifié par le serveur et contraintes en base (montants positifs, un seul côté par ligne) ; numérotation sans trou ; clôture de période opposable à toutes les écritures, réouverture réservée au propriétaire et auditée ; écritures BillFX idempotentes (source unique) et jamais « devinées » (devise étrangère ou montants incohérents mis de côté) ; export CSV permissionné, limité en débit, audité et protégé contre l'injection de formules ; téléchargement par token en mémoire, sans URL secrète.
11. **Temps déclaré, sans surveillance** (ScreenTimeFX, [ADR-010](../architecture/decisions/ADR-010-temps-declare-sans-surveillance.md)) : aucune capture d'écran ni relevé d'activité ; un temps n'est écrit que par son auteur (un responsable le consulte, ne le réécrit pas, y compris dans l'admin) ; pas de date future, 24 h par jour au plus sous verrou, un seul minuteur en cours (contrainte en base), verrouillage des temps anciens ; visibilité limitée à ses projets et à ses propres temps sans `screentimefx.view_all` ; suppressions et exports audités ; départ d'un membre : accès retiré, tâches libérées, historique conservé.
12. **Quotas d'offre** (ex. `max_leads`) appliqués sous verrou de ligne : pas de dépassement par requêtes concurrentes.

Prévention de l'escalade de privilèges — [apps/access/services.py](../../apps/backend/apps/access/services.py) :

- On ne peut jamais accorder un rôle contenant une permission que l'on ne possède pas.
- Seul un Owner attribue le rôle Owner.
- On ne peut pas modifier son propre rôle.
- On ne peut pas modifier / retirer un membre dont le rôle dépasse le sien.
- Une organisation garde toujours au moins un Owner.
- Les rôles système sont immuables ; un rôle personnalisé n'est utilisable que dans son organisation.

### Console d'administration ULB (`/platform`)

[apps/platform/permissions.py](../../apps/backend/apps/platform/permissions.py) — `test_platform_admin.py`

1. Toute route `/platform/…` passe par `PlatformPermission`. Un utilisateur hors de l'équipe ULB reçoit **404** : la console n'existe pas pour lui.
2. **2FA obligatoire**, sans exception (seule `GET /platform/me/` répond avant, pour guider l'utilisateur). Second facteur de moins de 12 h pour lire, de moins de 10 min pour écrire.
3. Permission explicite par méthode HTTP (`required_platform_permissions`). Une vue sans politique est refusée.
4. Anti-escalade : on ne gère que des rôles inférieurs au sien. Personne ne modifie son propre accès. Il reste toujours au moins un Propriétaire.
5. Le premier Propriétaire ne peut être créé qu'en ligne de commande, sur le serveur (`platform_owner`).
6. Les actions de modération exigent un motif et sont auditées (`platform.*`, rôle ULB inclus).

Guide : [platform-console.md](../modules/platform-console.md).

## 4. Validation des entrées

- Sérialiseurs **stricts** ([common/serializers.py](../../apps/backend/common/serializers.py)) : tout champ inconnu ou en lecture seule fait échouer la requête (anti *mass assignment*, ex. envoyer `"status": "active"` ou `"organization": "<autre id>"`).
- Codes ISO pays / devise, fuseaux IANA, URLs de logo en `https` uniquement, téléphone filtré.
- Identifiants en UUID v4 (non énumérables), validés par le routeur.
- Corps de requête limité à 1 Mo, JSON uniquement.
- ORM Django exclusivement : aucune requête SQL concaténée.

## 5. Invitations

[apps/organizations/services.py](../../apps/backend/apps/organizations/services.py) — `test_invitations.py`

- Token de 256 bits (`secrets.token_urlsafe(32)`) ; **seul son SHA-256 est stocké**.
- Le lien met le token dans le **fragment** (`#token=`) : il n'atteint jamais un serveur (logs, Referer). Le frontend l'efface de la barre d'adresse immédiatement.
- Le token voyage en corps `POST`, jamais dans une URL d'API.
- Acceptation réservée à un compte dont l'email **vérifié** correspond à l'invitation.
- Usage unique, expiration (7 jours), révocation, renvoi qui invalide l'ancien lien (5 renvois max).
- Réponse identique pour invitation inexistante / expirée / révoquée (pas d'oracle).
- Limite de sièges de l'offre vérifiée sous verrou de ligne (pas de dépassement par requêtes concurrentes).

## 6. Limitation de débit

DRF throttling ([config/settings/base.py](../../apps/backend/config/settings/base.py)) :

| Portée | Défaut |
|---|---|
| Anonyme | 30 / min |
| Utilisateur | 300 / min |
| Création d'organisation | 10 / heure |
| Envoi d'invitations | 20 / heure |
| Prévisualisation / acceptation d'invitation | 10 / min |
| Webhooks | 120 / min |

En production multi-serveurs, `REDIS_URL` est requis pour un compteur partagé.

## 7. En-têtes HTTP et transport

- API : `Content-Security-Policy: default-src 'none'`, `X-Frame-Options: DENY`, `nosniff`, `Cache-Control: no-store`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Resource-Policy`.
- Production : HTTPS forcé, HSTS 1 an + preload, cookies `Secure`.
- CORS : liste blanche exacte des origines frontend, en-têtes autorisés limités.
- Frontend : CSP stricte (voir [frontend.md](frontend.md)).

## 8. Audit et traçabilité

- Journal **append-only** : modification / suppression impossibles via l'application (`test_audit_log_is_append_only`). Admin en lecture seule.
- Chaque entrée : acteur, organisation, action, ressource, IP (anti-usurpation via `TRUSTED_PROXY_COUNT`), user-agent, `request_id`.
- Métadonnées assainies : les clés `token`, `password`, `secret`… sont masquées automatiquement.
- `X-Request-ID` sur chaque réponse et dans chaque ligne de log, affiché à l'utilisateur en cas d'erreur (« Référence support »).
- Les erreurs 500 ne divulguent rien au client.

## 9. Configuration et secrets

- Aucun secret dans le code. `.env` ignoré par git ; `.env.example` documente chaque variable.
- `config/settings/prod.py` **refuse de démarrer** si la clé secrète est faible, la base n'est pas PostgreSQL, Clerk n'est pas en https ou le secret webhook manque.
- `DEBUG` désactivé par défaut ; documentation API et admin Django **désactivées par défaut** (admin sur chemin configurable).
- Le frontend refuse de démarrer si on y place une clé secrète Clerk (`sk_…`) ou une API non https.

## 10. Limites connues et prochaines étapes

| Sujet | État | Action prévue |
|---|---|---|
| Suspension du compte Clerk lors d'une désactivation ULB | Désactivation locale (toutes les requêtes ULB sont refusées) | Bannir aussi via l'API Clerk si nécessaire |
| PostgreSQL Row-Level Security | Non activé (isolation applicative testée) | [ADR-005](../architecture/decisions/ADR-005-rls-differe.md) |
| Droits SQL append-only sur `audit_logs` | À configurer à l'installation de PostgreSQL | `REVOKE UPDATE, DELETE ON audit_logs FROM ulb_app;` |
| Paiement en ligne | Non branché (402 explicite) | Choix des prestataires par pays |
| PDF des factures archivé côté serveur | PDF produit par le navigateur ; valeur probante = données immuables + audit | Génération serveur + stockage objet ([ADR-008](../architecture/decisions/ADR-008-facturation-immuable.md)) |
| Conformité fiscale par pays (facture normalisée, e-invoicing) | Mentions légales configurables | Analyse pays par pays avant commercialisation |
| Envoi réel des messages TeamBox | Réponses journalisées uniquement | Connecteurs WhatsApp/e-mail avec secrets chiffrés et webhooks signés |
| Données personnelles des contacts | Consentement marketing horodaté, archivage | Export / effacement à la demande (droit d'accès et d'oubli) |
| Chiffrement des secrets d'intégration | Table prête, aucun secret stocké | Chiffrement applicatif ou gestionnaire de secrets avant le 1er connecteur |
| Gestionnaire de secrets | Variables d'environnement | Vault / AWS Secrets Manager / équivalent en production |
| Sauvegardes et restauration | Hors périmètre (pas d'infra) | À définir avec l'hébergement |
| Analyse de dépendances | Manuelle (`pip-audit`, `pnpm audit`) | À automatiser avec la CI |
| Conformité par pays (données personnelles) | — | Analyse juridique par pays cible |

Checklist avant tout déploiement : [production-checklist.md](production-checklist.md).
