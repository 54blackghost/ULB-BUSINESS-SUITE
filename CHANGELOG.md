# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Versionnement sémantique.

## [0.3.0] — 2026-12-22 — Console d'administration ULB + double authentification

### Ajouté
- **Console d'administration ULB** (`/platform`, domaine `apps.platform`) : vue d'ensemble, organisations (recherche, détail, suspension / réactivation motivées, attribution d'offre sans paiement), utilisateurs (détail, désactivation / réactivation), équipe ULB (ajout, changement de rôle, révocation avec historique), journal d'audit global.
- Rôles de l'équipe ULB **Support / Administrateur / Propriétaire** (9 permissions `platform.*`), anti-escalade, au moins un Propriétaire actif en permanence, aucune modification de son propre accès.
- Commande `platform_owner` pour désigner le premier Propriétaire (accès serveur requis).
- **Double authentification** appliquée côté serveur à partir du claim `fva` du token Clerk (`apps/identity/mfa.py`) : obligatoire pour la console (12 h en lecture, 10 min en écriture), politique `require_mfa` par organisation (Owner uniquement, avec garde-fous), option globale `MFA_REQUIRED_FOR_ALL`.
- Re-vérification « step-up » : réponse `403 reverification_required` compatible avec `useReverification` de Clerk, puis l'action est rejouée automatiquement (`src/lib/stepUp.js`).
- `GET /me/` expose `mfa_enabled`, `session_mfa_verified`, `platform_role` ; nouvelle route `POST /me/mfa/confirm/`.
- `User.mfa_enabled` synchronisé depuis le webhook Clerk (`two_factor_enabled`), à titre indicatif.
- Interface : page **Sécurité du compte** (composant Clerk `<UserProfile>`), bandeau d'incitation à la 2FA, écran « Double authentification requise », réglage 2FA dans les Paramètres, lien Console ULB pour l'équipe.
- Tests : 49 tests backend (accès, 2FA, `fva` absent ou mal formé, re-vérification, matrice des rôles, anti-escalade, audit, amorçage) et 5 tests frontend.
- Documentation : [platform-console.md](docs/modules/platform-console.md), [mfa.md](docs/security/mfa.md), API, modèle de sécurité, checklist.

### Corrigé
- Lecture des profils Clerk impossible : Cloudflare (devant l'API Clerk) rejetait le User-Agent par défaut de urllib (erreur 1010 → 403). Les appels envoient désormais `User-Agent: ulb-core/1.0`.
- Un compte créé sans profil (clé secrète absente, webhook non reçu) restait sans email : le profil est maintenant relu automatiquement (au plus une fois toutes les 10 min par compte). Nouvelle commande `sync_clerk_profiles`.
- « Confirmer avec mon code 2FA » échouait (403 `mfa_required`) juste après l'activation de la 2FA : une session sans preuve de second facteur reçoit désormais l'indice de re-vérification, et la fenêtre Clerk demande le code.
- Vérifications au démarrage (`ulb.E001`, `ulb.E002`, `ulb.W001`) : Django refuse de démarrer si `CLERK_ISSUER` est vide ou n'est pas en https (sinon tout répond 401), et avertit si `CLERK_SECRET_KEY` manque.

### Migrations
- `identity.0002_user_mfa_enabled`, `organizations.0002_organization_require_mfa`, `platform.0001_initial`.

## [0.2.0] — 2026-12-22 — Premier logiciel : RelanceFX + TeamBox

### Ajouté
- **Contacts** (domaine partagé) : CRUD, recherche, étiquettes, détection de doublons (409 + création forcée), consentement marketing horodaté, archivage audité.
- **RelanceFX** : pipeline par défaut créé à l'activation, étapes configurables (ordre, probabilité, garde-fous gagné/perdu), opportunités, déplacements avec motif de perte, historique, notes, relances (planification, échéances, retard), indicateurs, quota `max_leads` de l'offre Starter.
- **TeamBox** : conversations multi-canal, messages entrants / réponses / notes internes, assignation avec notification, statuts, rafraîchissement automatique, création d'opportunité depuis une conversation et liaison par événement.
- `OrganizationPermission.required_module` : accès refusé (`403 module_inactive`) si le logiciel n'est pas actif ou plus couvert par l'abonnement.
- 10 nouvelles permissions et leur répartition par rôle système.
- Événements `contact.*`, `lead.*`, `conversation.*`, `message.sent`.
- Interface web : section « Mes logiciels », `ModuleGate`, pages Contacts, RelanceFX (Kanban glisser-déposer, opportunités, fiche, relances, paramètres) et TeamBox (3 colonnes) ; bouton « Ouvrir » dans Mes applications.
- Tests : 40 tests backend supplémentaires (visibilité, assignation, références inter-organisations, quota, abonnement expiré, contrat front/back) et 8 tests frontend (liens assainis, endpoints anti-injection).
- Documentation : [docs/modules](docs/modules/README.md), ADR-007, API, architecture, modèle de sécurité, guides.

### Modifié
- Schéma OpenAPI : noms d'énumérations explicites (aucun avertissement de génération).

### Limites connues
- Les réponses TeamBox sont journalisées, pas envoyées (connecteurs WhatsApp/e-mail à venir).

## [0.1.0] — 2026-12-22 — Fondations ULB Core V1

### Ajouté
- **Backend Django (monolithe modulaire)** : domaines identity, access (RBAC), organizations, modules_registry, subscriptions, notifications, audit, events.
- Authentification Clerk : vérification RS256 complète (kid/JWKS, iss, exp, nbf, azp), provisioning des utilisateurs, webhook signé Svix idempotent.
- Organisations multiples par utilisateur, invitations sécurisées (token haché, lié à l'email vérifié, expirant, à usage unique).
- 18 permissions, 7 rôles système, rôles personnalisés avec prévention d'escalade de privilèges.
- Catalogue des 7 logiciels FX, activation selon l'offre, gestion des dépendances.
- Offres Starter / Business / Suite, période d'essai unique, limites d'utilisateurs, expiration paresseuse.
- Journal d'audit append-only, notifications internes, Transactional Outbox.
- Format d'erreur uniforme, X-Request-ID, en-têtes de sécurité, CORS strict, rate limiting par portée.
- Configuration de production « fail fast ».
- Commandes `bootstrap_core` et `process_outbox`.
- 95 tests backend (attaques JWT, isolation multi-tenant sur chaque route, RBAC, invitations, abonnements).
- **Frontend React** : authentification Clerk, onboarding, sélecteur d'organisation, dashboard, équipe, applications, abonnement, activité, notifications, paramètres, acceptation d'invitation ; thèmes clair/sombre ; client HTTP sécurisé ; CSP stricte ; 14 tests.
- Documentation : README, architecture, 6 ADR, modèle de sécurité, checklist de production, référence API, guides développeur.
