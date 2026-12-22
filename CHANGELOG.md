# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Versionnement sémantique.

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
