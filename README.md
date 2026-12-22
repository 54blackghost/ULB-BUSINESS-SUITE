# ULB Business Suite — ULB Core V1

Plateforme SaaS multi-tenant qui réunit les sept logiciels FX (AdsFX, SendFX, TeamBox, RelanceFX, BillFX, CountFX, ScreenTimeFX) derrière **un seul compte**.

Ce dépôt contient le socle **ULB Core** :

| Partie | Technologie | Dossier |
|---|---|---|
| Backend (API) | Python 3.13 · Django 5.2 LTS · Django REST Framework | [apps/backend](apps/backend) |
| Frontend web | React 19 · JavaScript · Vite · Tailwind CSS 4 | [apps/web](apps/web) |
| Authentification | Clerk (identité) + Django (autorisations) | — |
| Documentation | Markdown | [docs](docs) |

> Hors périmètre volontaire de cette étape : Docker, CI/CD, Celery/Redis obligatoires, application mobile Expo. Voir [docs/architecture/decisions](docs/architecture/decisions).

---

## Ce qui fonctionne aujourd'hui

1. Inscription / connexion (email, Google, MFA, vérification email) via Clerk.
2. Synchronisation sécurisée des utilisateurs Clerk → Django (webhook signé + provisioning à la volée).
3. Création de plusieurs organisations ; un utilisateur peut appartenir à plusieurs et passer de l'une à l'autre.
4. Invitations de collaborateurs (lien à usage unique, haché en base, lié à l'email vérifié, expirant).
5. Rôles système (Owner, Admin, Manager, Accountant, Marketer, Sales, Employee) + rôles personnalisés, avec protection anti-escalade.
6. Catalogue des 7 logiciels, activation / désactivation selon l'abonnement.
7. Offres (Starter gratuit, Business, Suite) avec période d'essai et limites d'utilisateurs.
8. Notifications internes, journal d'audit infalsifiable, bus d'événements fiable (Transactional Outbox).
9. Tableau de bord, équipe, paramètres, abonnement, activité, notifications — interface claire et sombre.
10. **Premier logiciel : RelanceFX + TeamBox** ([docs/modules](docs/modules/README.md)) :
    - **Contacts** partagés (détection de doublons, consentement marketing horodaté, archivage) ;
    - **RelanceFX** : pipeline Kanban configurable, opportunités, relances, indicateurs, quota par offre ;
    - **TeamBox** : boîte de réception partagée, assignation, notes internes, statuts, création d'opportunité depuis une conversation ;
    - accès réservé aux logiciels activés et payés, visibilité « mes dossiers » pour les commerciaux.
11. **BillFX — facturation** ([guide](docs/modules/billfx.md)) : devis → factures → paiements (Mobile Money, virement, espèces…), avoirs d'annulation, catalogue d'articles, numérotation légale sans trou, factures émises immuables, calculs au franc près côté serveur, version imprimable / PDF, et devis brouillon préparé automatiquement quand une opportunité RelanceFX est gagnée.
12. **CountFX — comptabilité** ([guide](docs/modules/countfx.md)) : plan comptable SYSCOHADA simplifié, factures et paiements BillFX comptabilisés automatiquement, dépenses en une saisie, écritures manuelles équilibrées, contre-passation, clôture de période, trésorerie, TVA, balance, grand livre, compte de résultat et export CSV pour l'expert-comptable.
13. **ScreenTimeFX — tâches et temps** ([guide](docs/modules/screentimefx.md)) : projets et tableau Kanban, attribution et échéances, minuteur et feuilles de temps déclarées par chacun, charge de l'équipe, rapports par collaborateur / projet / tâche et export CSV — **sans aucune surveillance d'écran**.
14. **Console d'administration ULB** (`/platform`) pour vous et vos employés : organisations, comptes, offres, équipe ULB, audit global, avec des rôles Support / Administrateur / Propriétaire ([guide](docs/modules/platform-console.md)).
15. **Double authentification** : obligatoire pour la console, activable par organisation ou pour toute la plateforme, et re-vérification avant les actions sensibles ([guide](docs/security/mfa.md)).

**Tests : 279 tests backend (dont toutes les attaques JWT connues, l’isolation inter-entreprises sur chaque route, la console ULB et la 2FA, l'intégrité de la facturation, de la comptabilité et des temps déclarés, et le contrat front/back) + 48 tests frontend.**

---

## Installation (Windows)

### Prérequis

- Python 3.13 — `python --version`
- Node.js 22+ et pnpm — `node --version`, `pnpm --version` (installer pnpm : `npm install -g pnpm`)
- Un compte [Clerk](https://clerk.com) (gratuit) avec une application de **développement**

### 1. Configurer Clerk (une seule fois)

Dans le tableau de bord Clerk de votre application **Development** :

1. **Configure → API keys** : notez la *Publishable key* (`pk_test_...`), la *Secret key* (`sk_test_...`) et la *Frontend API URL* (`https://xxx.clerk.accounts.dev`).
2. **User & authentication** : activez Email et Google ; exigez la vérification de l'email. Section **Multi-factor** : activez *Authenticator application* et *Backup codes* ([docs/security/mfa.md](docs/security/mfa.md)).
3. (Optionnel en local) **Webhooks** : ajoutez un endpoint `https://<votre-tunnel>/api/v1/webhooks/clerk/` avec les événements `user.created`, `user.updated`, `user.deleted`, et notez le *Signing secret* (`whsec_...`). Sans webhook, le backend crée l'utilisateur à sa première requête (si `CLERK_SECRET_KEY` est renseignée).

> Créez trois instances Clerk distinctes (Development, Staging, Production) et ne partagez jamais une clé secrète entre elles.

### 2. Backend

```powershell
cd apps\backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
# Éditez .env : CLERK_ISSUER, CLERK_SECRET_KEY, (CLERK_WEBHOOK_SECRET)
python manage.py migrate
python manage.py bootstrap_core
python manage.py runserver
```

L'API répond sur http://localhost:8000/api/v1/health/ et sa documentation interactive sur http://localhost:8000/api/docs/ (dev uniquement).

### 3. Frontend

Dans un second terminal :

```powershell
cd apps\web
pnpm install
copy .env.example .env.local
# Éditez .env.local : VITE_CLERK_PUBLISHABLE_KEY
pnpm dev
```

Ouvrez http://localhost:5173, créez un compte, puis votre première organisation.

> Si PowerShell bloque l'activation du venv : `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

---

## Commandes utiles

| Action | Commande |
|---|---|
| Tests backend | `cd apps\backend; .\.venv\Scripts\python -m pytest` |
| Lint backend | `cd apps\backend; .\.venv\Scripts\ruff check .` |
| Tests frontend | `cd apps\web; pnpm test` |
| Lint frontend | `cd apps\web; pnpm lint` |
| Build frontend | `cd apps\web; pnpm build` puis `pnpm preview` (avec en-têtes de sécurité) |
| Données de référence | `python manage.py bootstrap_core` (idempotent) |
| Traiter les événements | `python manage.py process_outbox` (`--loop` pour un worker continu) |
| Relire les profils depuis Clerk (comptes sans email) | `python manage.py sync_clerk_profiles` |
| Désigner le premier Propriétaire de la console ULB | `python manage.py platform_owner --email vous@exemple.com` |
| Exporter le schéma OpenAPI | `python manage.py spectacular --file docs/api/openapi.yaml` |

En développement, les emails (invitations) s'affichent dans le terminal du backend.

---

## Structure

```
ULB_Business_Suite/
├── apps/
│   ├── backend/                 Django — monolithe modulaire
│   │   ├── config/              settings (base, dev, test, prod), urls
│   │   ├── common/              erreurs uniformes, middlewares de sécurité, sérialiseurs stricts
│   │   ├── apps/
│   │   │   ├── identity/        utilisateurs, vérification JWT Clerk, webhooks
│   │   │   ├── access/          RBAC : permissions, rôles, contrôle d'accès multi-tenant
│   │   │   ├── organizations/   entreprises, adhésions, invitations, dashboard
│   │   │   ├── modules_registry/ catalogue et activation des logiciels FX
│   │   │   ├── subscriptions/   offres, abonnements, droits (entitlements)
│   │   │   ├── notifications/   notifications internes
│   │   │   ├── audit/           journal d'audit append-only
│   │   │   ├── events/          Transactional Outbox + déduplication des webhooks
│   │   │   ├── contacts/        référentiel clients partagé
│   │   │   ├── relancefx/       CRM : pipeline, opportunités, relances
│   │   │   ├── teambox/         boîte de réception partagée
│   │   │   ├── billfx/          facturation : devis, factures, avoirs, paiements
│   │   │   ├── countfx/         comptabilité : écritures, dépenses, états, export
│   │   │   └── screentimefx/    tâches et temps : projets, Kanban, minuteur, rapports
│   │   └── tests/               tests de sécurité et fonctionnels
│   └── web/                     React — portail ULB Business Suite
│       └── src/
│           ├── lib/api/         client HTTP sécurisé, catalogue des endpoints
│           ├── context/         API, organisation active, thème
│           ├── components/      design system (ui/) et structure (layout/)
│           └── pages/           écrans (pages/crm : Contacts, RelanceFX, TeamBox · pages/billfx : BillFX · pages/countfx : CountFX · pages/screentimefx : ScreenTimeFX)
└── docs/                        architecture, sécurité, API, guides
```

## Documentation

- [Architecture](docs/architecture/overview.md) et [décisions (ADR)](docs/architecture/decisions)
- [Modèle de sécurité](docs/security/security-model.md) et [checklist de mise en production](docs/security/production-checklist.md)
- [Logiciels livrés : Contacts, RelanceFX, TeamBox, BillFX, CountFX, ScreenTimeFX](docs/modules/README.md)
- [Console d'administration ULB](docs/modules/platform-console.md) · [Double authentification](docs/security/mfa.md)
- [Référence API](docs/api/README.md)
- [Guide du développeur backend](docs/guides/backend.md) · [frontend](docs/guides/frontend.md)
- [Journal des modifications](CHANGELOG.md)
- Spécifications d'origine : [ULB_BUSINESS_SUITE.md](ULB_BUSINESS_SUITE.md), [Cahier_de_charge.txt](Cahier_de_charge.txt)
