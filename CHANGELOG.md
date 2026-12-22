# Journal des modifications

Format inspiré de [Keep a Changelog](https://keepachangelog.com/fr/1.1.0/). Versionnement sémantique.

## [0.6.0] — 2026-12-23 — ScreenTimeFX : tâches et temps

### Ajouté
- **ScreenTimeFX** (`apps.screentimefx`, [docs/modules/screentimefx.md](docs/modules/screentimefx.md)) : projets (couleur, responsable, membres, archivage), tâches (statut, priorité, attribution, échéance, estimation, commentaires) et **tableau Kanban** avec glisser-déposer.
- **Temps déclaré, sans surveillance** ([ADR-010](docs/architecture/decisions/ADR-010-temps-declare-sans-surveillance.md)) : minuteur (un seul en cours, contrainte en base) et saisie manuelle ; seul l'auteur écrit son temps (un responsable consulte, ne réécrit pas, y compris dans l'admin) ; pas de date future ; 24 h par jour au plus sous verrou ; verrouillage des temps anciens (14 jours par défaut) ; suppressions auditées.
- Visibilité par projet : sans `screentimefx.view_all`, uniquement ses projets et ses propres temps (404 sinon).
- Tableau de bord personnel et **vue d'équipe** (tâches par statut, en retard, non attribuées, charge par collaborateur, temps par projet) ; feuille de temps hebdomadaire ; rapports par collaborateur, projet ou tâche (estimé vs passé) ; **export CSV** audité et limité (30/heure).
- 5 permissions `screentimefx.*` : tout rôle peut gérer ses tâches et son temps ; Manager : gestion et vue d'équipe ; Accountant : vue d'équipe et export.
- Interconnexion : `member.removed` retire la personne des projets, libère ses tâches ouvertes et abandonne son minuteur, en conservant ses temps ; événements `project.created`, `task.created`, `task.completed`, `time.logged`.
- Interface : minuteur toujours visible, aujourd'hui, projets, tableau, liste des tâches, fiche tâche, feuille de temps, rapports, paramètres ; saisie des durées en langage courant (`1h30`, `45m`, `1:15`, `1,5h`).
- Tests : 21 tests backend (rôles, visibilité, isolation inter-organisations, injection de champs, attribution, Kanban, archivage, suppressions, règles du temps, auteur seul, verrouillage, minuteur plafonné et abandonné avec vraie transaction, rapports, export sûr et audité, départ d'un membre, contrat front/back) et 6 tests frontend.

### Modifié
- Neutralisation des formules CSV extraite dans `common/spreadsheet.py`, partagée par CountFX et ScreenTimeFX.

### Migrations
- `screentimefx.0001_initial`. Relancer `python manage.py bootstrap_core` (nouvelles permissions).

### Limites connues
- Pas de rappels d'échéance programmés, de sous-tâches ni de pièces jointes ; un minuteur traversant minuit est imputé au jour de démarrage ; pas encore de facturation du temps vers BillFX.

## [0.5.0] — 2026-12-22 — CountFX : comptabilité

### Ajouté
- **CountFX** (`apps.countfx`, [docs/modules/countfx.md](docs/modules/countfx.md)) : comptabilité en partie double avec plan comptable **SYSCOHADA simplifié** (à faire valider par un expert-comptable) et journaux VT, AC, BQ, CA, MM, OD créés à l'activation.
- Écritures manuelles : brouillon (déséquilibre toléré) puis validation serveur (équilibre, comptes actifs, période ouverte) ; numérotation `JOURNAL-ANNÉE-00001` sans trou ; **écriture validée définitive**, correction par **contre-passation** ([ADR-009](docs/architecture/decisions/ADR-009-comptabilite-ecritures-definitives.md)).
- Dépenses en une saisie (payées ou dettes fournisseurs, TVA déductible), validées immédiatement ; événement `expense.recorded`.
- **Comptabilisation automatique BillFX** : factures, avoirs, paiements (journal selon le moyen : caisse, Mobile Money, banque) et annulations de paiement ; idempotente (source unique en base) ; opérations en devise étrangère ou incohérentes **mises de côté** pour traitement manuel, jamais devinées ; rattrapage de l'historique à l'activation et sur demande (10/heure, audité).
- Clôture de période : opposable à toutes les écritures (y compris automatiques, reportées au premier jour ouvert), refusée s'il reste des brouillons, réouverture réservée au propriétaire, changements audités.
- États : tableau de bord (résultat du mois et de l'exercice, trésorerie par journal, TVA à reverser, créances, dettes), balance, grand livre avec solde progressif, compte de résultat.
- **Export CSV** des écritures (format proche du FEC, `;`, BOM UTF-8) : permission `countfx.export`, 30/heure, audité, cellules neutralisées contre l'injection de formules.
- 5 permissions `countfx.*` : rôle Accountant complet, Manager en lecture.
- Interface : tableau de bord, écritures (filtres), saisie avec indicateur d'équilibre exact (BigInt), fiche écriture (validation, suppression de brouillon, contre-passation), dépense, grand livre, balance, résultat, plan comptable, paramètres et export.
- Client HTTP : `api.download()` pour récupérer un fichier avec le token, sans cookie ni redirection, nom de fichier assaini.
- Tests : 31 tests backend (matrice des rôles, isolation inter-organisations, numérotation, équilibre, injection de champs serveur, contre-passation, clôture et réouverture, dépenses, événements BillFX idempotents / falsifiés / en devise étrangère, rattrapage, états, export sûr et audité, contrat front/back) et 8 tests frontend.

### Modifié
- Payload des événements BillFX (`invoice.created`, `credit_note.issued`…) enrichi de `customer_name`, `subtotal`, `tax_total` et `issue_date`, nécessaires à la comptabilisation.
- Paramètres de test : débits `countfx_sync` et `countfx_export` relevés comme les autres portées.
- Modèle de sécurité : nouvel item « Intégrité comptable » ; correction de la numérotation des items (deux « 9. »).

### Migrations
- `countfx.0001_initial`. Relancer `python manage.py bootstrap_core` (nouvelles permissions).

### Limites connues
- Mono-devise ; pas d'écritures d'inventaire, de clôture d'exercice avec report à nouveau, de lettrage ni de rapprochement bancaire ; TVA à reverser estimée.

## [0.4.0] — 2026-12-22 — BillFX : facturation

### Ajouté
- **BillFX** (`apps.billfx`, [docs/modules/billfx.md](docs/modules/billfx.md)) : devis, factures, avoirs, paiements, catalogue d'articles, paramètres de facturation (préfixes, TVA, délais, mentions légales RCCM / n° contribuable / banque).
- Cycle de vie complet : devis envoyé / accepté / refusé, conversion en facture, émission, paiements partiels ou totaux, annulation par avoir, duplication.
- Numérotation légale `PRÉFIXE-ANNÉE-00001` **sans trou**, attribuée à l'émission sous verrou ([ADR-008](docs/architecture/decisions/ADR-008-facturation-immuable.md)).
- Montants calculés uniquement par le serveur (`Decimal`, arrondi par ligne au demi supérieur, à l'unité pour le franc CFA) ; récapitulatif par taux de TVA ; instantanés client / vendeur figés à l'émission.
- Paiements (espèces, Mobile Money, virement, carte, chèque) plafonnés au reste dû, verrouillés, annulables avec motif mais jamais supprimés.
- Interconnexion : une opportunité RelanceFX gagnée (`lead.converted`) prépare un **devis brouillon** ; chaque encaissement publie `payment.confirmed` (pour CountFX).
- 6 permissions `billfx.*` ; rôle Accountant : facturation complète + `contacts.manage` ; Manager et Sales : création et émission (Sales limité à ses documents, sans encaissement ni annulation).
- Quota Starter : 30 factures émises par mois (`max_invoices_per_month`).
- Interface : tableau de bord, listes devis / factures / avoirs, éditeur de lignes avec aperçu exact des totaux (BigInt), fiche document, paiements, catalogue, paramètres, **version imprimable / PDF** ; documents liés sur les fiches contact et opportunité.
- Tests : 41 tests backend (numérotation, absence de trou après échec, immuabilité, injection de montants, isolation inter-organisations, visibilité par rôle, paiements, avoirs, quota, audit, événement idempotent et falsifié, contrat front/back) et 7 tests frontend.

### Modifié
- Contacts accessibles dès que BillFX est actif.
- `formatMoney` respecte les décimales propres à chaque devise (XOF : 0, EUR : 2) au lieu de tout arrondir à l'unité.
- Payload de `lead.stage_changed` / `lead.converted` enrichi de `title` et `owner_id`.

### Corrigé
- Erreur « useApi doit être utilisé dans <ApiProvider> » après un rechargement à chaud : les objets de contexte React sont isolés dans `src/context/contexts.js` pour garder leur identité.

### Migrations
- `billfx.0001_initial`. Relancer `python manage.py bootstrap_core` (nouvelles permissions et quota Starter).

### Limites connues
- Pas d'envoi des documents par e-mail / WhatsApp (« Marquer envoyé » trace l'envoi) ; PDF généré par le navigateur.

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
