# Nous aurons trois niveaux :

1. ULB Business Suite : la plateforme principale à laquelle les clients se connectent.
2. ULB Core : le moteur central qui gère les utilisateurs, les entreprises, les abonnements, les permissions, les données communes et les intégrations.
3. Les sept logiciels FX : des produits indépendants dans leur utilisation commerciale, mais connectés techniquement à ULB Core.

# Notre architecture commerciale

# ULB BUSINESS SUITE
Portail central • Dashboard • Espace client


# ULB CORE

Identité • Organisations • Permissions • Abonnements • API • Sécurité


AdsFX

Publicité
Module activable


SendFX

Marketing
Module activable


TeamBox

Communication
Module activable


RelanceFX

CRM
Module activable


BillFX

Facturation
Module activable


CountFX

Comptabilité
Module activable


ScreenTimeFX

Productivité
Module activable




# INFRASTRUCTURE COMMUNE

PostgreSQL • Redis • Stockage • Notifications • Journaux • Services IA


# Comment fonctionnera la vision hybride ?
Un client pourra :
- Acheter uniquement BillFX.
- Acheter TeamBox et RelanceFX.
- Souscrire à AdsFX, SendFX et CountFX.
- Prendre un abonnement global donnant accès à toute la suite.
Chaque logiciel aura son propre espace fonctionnel, son interface, ses fonctionnalités et ses permissions.

Mais les utilisateurs ne devront pas créer sept comptes différents.

Par exemple, lorsqu'un client crée un prospect dans RelanceFX, il pourra retrouver les informations commerciales nécessaires dans TeamBox ou BillFX, sous réserve des permissions appropriées.

C'est cette interconnexion qui donnera sa valeur à notre plateforme.


# 2. Définition technique de ULB Core
Premier chantier de développement
ULB Core est le cœur du système. Il doit être développé avant les fonctionnalités métier des sept logiciels.

Je propose de le diviser en dix composants.

# 2.1. Identity — Gestion des utilisateurs
Un utilisateur pourra créer son compte avec :
- Adresse email.
- Mot de passe.
- Connexion Google.
- Vérification de son adresse email.
- Réinitialisation de son mot de passe.
- Authentification à deux facteurs.
Il pourra appartenir à plusieurs entreprises.

Exemple :

Un consultant peut travailler pour trois entreprises différentes. Il pourra passer d'un espace de travail à l'autre sans devoir se déconnecter.

# 2.2. Organization — Gestion des entreprises
Chaque entreprise disposera de son propre espace.

Informations principales :
- Nom commercial.
- Nom légal.
- Logo.
- Pays.
- Ville.
- Adresse.
- Numéro de téléphone.
- Email professionnel.
- Devise principale.
- Fuseau horaire.
- Secteur d'activité.
Nous devons prévoir plusieurs utilisateurs par organisation.

# 2.3. RBAC — Gestion des rôles
Je propose ces rôles initiaux :
Rôle	Permissions
Owner	Contrôle total
Admin	Gestion de l'entreprise
Manager	Gestion des équipes
Accountant	Accès financier
Marketer	Accès marketing
Sales	Accès commercial
Employee	Accès limité

Nous pourrons également créer des permissions personnalisées.

Un commercial ne doit pas nécessairement avoir accès aux rapports comptables de l'entreprise.

# 2.4. Subscription — Gestion des abonnements
Le système doit savoir :
- Quels logiciels sont actifs.
- Quel abonnement est utilisé.
- Quand l'abonnement expire.
- Combien d'utilisateurs sont autorisés.
- Quelles fonctionnalités sont disponibles.
- Quelles limites d'utilisation s'appliquent.
Exemple : un client souscrit à BillFX Business et RelanceFX Starter.

ULB Core doit automatiquement lui accorder les fonctionnalités correspondantes.

# 2.5. Module Registry — Le système d'activation
C'est un composant particulièrement important pour notre architecture hybride.

Chaque module doit être enregistré avec :
- Un identifiant unique.
- Un nom.
- Une description.
- Une version.
- Un statut de disponibilité.
- Des plans tarifaires.
- Des fonctionnalités.
- Des dépendances éventuelles.
Exemple : MODULES = {
    "billfx": {
        "name": "BillFX",
        "enabled": True,
        "requires": ["organization"],
    },
    "relancefx": {
        "name": "RelanceFX",
        "enabled": True,
        "requires": ["organization"],
    },
} Ce code est seulement une illustration : en production, les modules et leurs droits devront être administrés dans la base de données, pas uniquement dans une constante Python.


# Architecture technique recommandée
Compte tenu de tes objectifs de développement et des technologies que tu utilises déjà, je recommande de conserver React, React Native, Django et PostgreSQL comme fondations. 

Mais je veux apporter une précision : nous allons privilégier une architecture Modular Monolith (monolithe modulaire).

Pourquoi ?

Parce que nous développons une suite de sept logiciels. Si nous créons immédiatement sept backends indépendants, nous allons multiplier les coûts, les problèmes de communication et la maintenance.

Avec un monolithe modulaire, nous avons un backend principal organisé en domaines clairement séparés. Chaque module possède ses propres modèles, services, API et règles métier.

Plus tard, certains services pourront devenir indépendants si leur volume ou leurs besoins techniques le justifient.

# Frontend Web
React + JavaScript + Vite + TailwindCss
Interface principale de gestion et tableaux de bord.

# Mobile
React Native + Expo
Application mobile Android et iOS.

# Backend
Django + Django REST Framework
Logique métier, API, sécurité et administration.

# Database
PostgreSQL
Données structurées, transactions et isolation des entreprises.

# Cache et tâches
Redis + Celery
Cache, tâches asynchrones et traitements programmés.

# Infrastructure
# Docker + CI/CD
# Conteneurisation, tests et déploiement.

Autres outils à prévoir :
Besoin	    Technologie
Temps réel: 	Django Channels + WebSockets
Documentation API :   	OpenAPI + drf-spectacular
Stockage des fichiers :	S3 compatible
Monitoring:	Prometheus + Grafana
Erreurs applicatives	Sentry
Tests backend	Pytest
Tests frontend	Vitest + Playwright
Gestion du code	GitHub


# 3.3. Structure du projet
Je propose un monorepo au début, pour faciliter le partage de code, la gestion des versions et les déploiements coordonnés.

# ULB-BUSINESS-SUITE/
│
├── apps/
│   ├── web/                  # React + JavaScript
│   ├── mobile/               # React Native + Expo
│   └── backend/              # Django
│
├── packages/
│   ├── ui/                   # Design system partagé
│   ├── types/                # Types JavaScript
│   ├── api-client/           # Client API partagé
│   └── config/               # Configurations communes
│
├── infrastructure/
│   ├── docker/
│   ├── nginx/
│   ├── monitoring/
│   └── deployment/
│
├── docs/
│   ├── architecture/
│   ├── api/
│   ├── security/
│   └── business/
│
├── docker-compose.yml
├── .env.example
└── README.md

# Dans le backend :
backend/
│
├── config/
│   ├── settings/
│   ├── urls.py
│   └── celery.py
│
├── apps/
│   ├── identity/
│   ├── organizations/
│   ├── permissions/
│   ├── subscriptions/
│   ├── modules_registry/
│   ├── integrations/
│   ├── notifications/
│   ├── audit/
│   │
│   ├── adsfx/
│   ├── sendfx/
│   ├── teambox/
│   ├── relancefx/
│   ├── billfx/
│   ├── countfx/
│   └── screentimefx/
│
├── common/
├── tests/
└── manage.py
Chaque application Django devra avoir ses propres fichiers models.py, serializers.py, views.py, services.py, permissions.py, urls.py et tests selon sa complexité.

# 4. Conception de la base de données
C'est probablement l'une des décisions les plus importantes de tout le projet.

Nous devons construire une architecture multi-tenant.

Qu'est-ce que cela signifie ?

Imaginons que 1 000 entreprises utilisent ULB Business Suite.

Elles utilisent la même infrastructure, mais chacune doit avoir accès uniquement à ses propres données.

L'entreprise A ne doit jamais pouvoir consulter les factures, les conversations ou les prospects de l'entreprise B.

# 4.1. Les entités principales
Voici les principales tables de ULB Core.
Table	Fonction
users ->	Comptes utilisateurs
organizations -> Entreprises
memberships	Utilisateurs -> appartenant aux entreprises
roles ->	Rôles
permissions ->	Permissions
role_permissions ->	Permissions des rôles
subscriptions ->	Abonnements
plans ->	Offres commerciales
modules	 -> Logiciels disponibles
organization_modules ->	Modules activés par entreprise
invoices ->	Factures d'abonnement ULB
payments ->	Paiements
integrations ->	Connexions externes
audit_logs ->	Historique des opérations

Attention : les factures générées par BillFX pour les clients de nos entreprises et les factures d'abonnement émises par ULB doivent être deux domaines distincts.

# 4.3. Stratégie multi-tenant
Je recommande au lancement :
- Une base PostgreSQL.
- Un schéma applicatif partagé.
- Une colonne organization_id dans chaque table contenant des données propres à une entreprise.
- Des filtres d'accès systématiques.
- Des contraintes de clés étrangères cohérentes avec l'organisation.
- PostgreSQL Row-Level Security (RLS) comme couche de protection supplémentaire, après définition rigoureuse du contexte de connexion.
Il ne faudra jamais se fier uniquement au frontend pour contrôler l'accès aux données.

Chaque requête devra vérifier l'identité, l'organisation active et les permissions côté backend.

Nous devrons également tester explicitement les tentatives d'accès inter-organisations.

# 5. L'expérience utilisateur : comment sera organisée la plateforme ?
Je veux que ULB Business Suite ait une identité visuelle immédiatement reconnaissable.

Je propose :
- Fond principal : blanc ou gris très clair.
- Mode sombre disponible.
- Orange doux ULB : #FFA500.
- Noir élégant : #171717.
- Typographie : Inter.
- Interface moderne, sobre, professionnelle.
- Navigation latérale.
- Cartes statistiques.
- Tableaux interactifs.
- Graphiques et rapports.

# Tableau de bord principal
Le client devra retrouver :
1. Vue générale de son entreprise.
2. Logiciels activés.
3. Indicateurs importants.
4. Notifications.
5. Activités récentes.
6. Abonnement actuel.
7. Gestion des utilisateurs.
Exemple de navigation
ULB BUSINESS SUITE
│
├── Dashboard
│
├── My Workspace
│   ├── Overview
│   ├── Team
│   └── Settings
│
├── My Applications
│   ├── AdsFX
│   ├── SendFX
│   ├── TeamBox
│   ├── RelanceFX
│   ├── BillFX
│   ├── CountFX
│   └── ScreenTimeFX
│
├── Integrations
│
├── Billing & Subscription
│
└── Help & Support

# 6. Interconnexion des sept logiciels
C'est ici que nous devons réfléchir au-delà de simples applications indépendantes.

Prenons un exemple concret.

Une entreprise reçoit une demande de devis via WhatsApp.
1. TeamBox reçoit la conversation.
2. Le commercial identifie un nouveau prospect.
3. RelanceFX enregistre le prospect et suit son évolution.
4. SendFX peut ensuite participer à une campagne marketing ciblée, dans le respect des consentements.
5. Lorsque le prospect accepte l'offre, BillFX génère le devis puis la facture.
6. CountFX récupère les informations financières nécessaires après enregistrement du paiement.
7. AdsFX mesure les performances de la campagne qui a contribué à l'acquisition du client.
8. ScreenTimeFX permet au responsable de suivre les tâches de l'équipe.
Le parcours d'un client dans ULB
1. Acquisition
   
   AdsFX et SendFX attirent les prospects.
2. Communication
   
   TeamBox centralise les échanges.
3. Conversion
   
   RelanceFX suit les opportunités.
4. Facturation
   
   BillFX produit les documents commerciaux.
5. Finance
   
   CountFX suit les mouvements financiers.
6. Organisation
   
   ScreenTimeFX suit le travail des collaborateurs.

Pour réaliser cela proprement, nous utiliserons des événements métier internes.

Exemple :
customer.created
lead.converted
conversation.received
invoice.created
payment.confirmed
campaign.completed

Les modules pourront réagir à ces événements sans être directement dépendants les uns des autres.

Je recommande un système d'événements applicatifs et un pattern Transactional Outbox pour éviter de perdre des événements lorsque la base de données est mise à jour mais que le traitement asynchrone échoue.

# 7. Sécurité et fiabilité
Nous ne construisons pas seulement des logiciels : nous allons héberger des informations commerciales et financières appartenant à des entreprises.

Voici les exigences non négociables :
Domaine	Exigence
Authentification	Sessions sécurisées ou JWT avec rotation des refresh tokens
Autorisations	RBAC et contrôle par organisation
Données	Isolation multi-tenant
Transport	HTTPS obligatoire
Secrets	Variables sécurisées et gestionnaire de secrets
Audit	Journalisation des opérations sensibles
Sauvegardes	Backups automatiques et tests de restauration
API	Limitation de débit et validation des entrées
Fichiers	Contrôle des types, tailles et accès
Développement	Tests de sécurité et dépendances surveillées

Nous devrons également prévoir :
- Une politique de confidentialité.
- Des conditions générales d'utilisation.
- Des règles de conservation et suppression des données.
- Une politique de gestion des incidents.
- Des procédures de récupération après sinistre.
Pour le marché africain, nous ne devons pas considérer la réglementation comme identique dans tous les pays. Il faudra une analyse par pays concernant la protection des données, les paiements, la facturation et les obligations comptables.

# 9. Roadmap de développement
Je propose une première feuille de route de 6 mois. C'est une estimation de planification pour une petite équipe, à ajuster après le choix des ressources humaines et du périmètre.
Roadmap — 6 mois
    1. Mois 1
    Architecture et conception
    - Cahier des charges ULB Core.
    - Architecture backend.
    - Modèle de données.
    - Design system.
    - Configuration GitHub.
    - Docker et environnement de développement.
    2. Mois 2
    Identity et Organization
    - Inscription et connexion.
    - Gestion des utilisateurs.
    - Création des entreprises.
    - Espaces de travail.
    - Rôles et permissions.
    - Isolation multi-tenant.
    3. Mois 3
    Abonnements et Module Registry
    - Plans tarifaires.
    - Activation des logiciels.
    - Gestion des accès.
    - Gestion des quotas.
    - Administration centrale.
    - Notifications.
    4. Mois 4
    Première version de ULB Business Suite
    - Dashboard principal.
    - Catalogue des logiciels.
    - Gestion des abonnements.
    - Gestion des équipes.
    - Paramètres des entreprises.
    - Tests de sécurité.
    5. Mois 5
    Première intégration métier
    - Connecter RelanceFX et TeamBox.
    - Tester les événements internes.
    - Tester les parcours clients.
    - Déployer un environnement pilote.
    6. Mois 6
    Bêta privée et commercialisation
    - Onboarder 5 à 10 entreprises pilotes.
    - Collecter les retours.
    - Corriger les problèmes.
    - Mesurer l'utilisation.
    - Préparer le lancement commercial.

Un point important : même si ULB Core est notre premier chantier, nous devons valider les besoins réels avec les futurs utilisateurs dès le premier mois. Il serait risqué de passer six mois à construire une plateforme centrale sans tester les parcours métier.


# 10. Organisation de l'équipe
Voici l'équipe idéale à terme :
Fonction	Responsabilité
Product Owner	Vision et priorités
UI/UX Designer	Expérience utilisateur
Frontend Developer	React
Backend Developer	Django
Mobile Developer	React Native
DevOps Engineer	Infrastructure
QA Engineer	Qualité et tests
Marketing / Sales	Acquisition clients

Au départ, une petite équipe de 3 à 4 personnes polyvalentes peut suffire pour construire le premier MVP.

ULB Agence pourra assurer une partie du branding, du design, de la communication et du marketing de lancement.

# 12. Les risques à anticiper
Risque	Notre réponse
Vouloir tout développer	Prioriser les modules
Architecture trop complexe	Modular Monolith
Manque de clients	Tests terrain précoces
Coûts d'API élevés	Quotas et facturation à l'usage
Difficulté d'intégration WhatsApp	API officielle et intégration progressive
Erreurs financières	Validation par des professionnels
Fuite de données	Multi-tenant sécurisé et audits
Difficulté d'expansion	Localisation par pays

# 13. Ce que nous devons construire en premier : ULB Core V1
Je veux maintenant ramener tout ce travail à un premier objectif concret.

Notre première livraison ne sera pas AdsFX, TeamBox ou BillFX.

Ce sera une plateforme centrale fonctionnelle permettant à une entreprise de :
1. Créer un compte ULB.
2. Créer son entreprise.
3. Inviter des collaborateurs.
4. Attribuer des rôles.
5. Se connecter à son espace de travail.
6. Consulter les logiciels disponibles.
7. Activer un logiciel.
8. Gérer son abonnement.
9. Consulter ses paramètres.
10. Consulter l'historique de ses activités.


# ULB CORE V1
The Foundation of ULB Business Suite
Architecture validée
Public Launch
Multi-tenant SaaS

Document de spécifications techniques · Version 1.0 · 31 octobre 2026

Nous allons maintenant passer de la vision stratégique à une véritable spécification technique exploitable par des développeurs.

Tes décisions sont les suivantes :
Décision	Choix retenu
Backend	Django Modular Monolith
Frontend	Monorepo React + React Native
Authentification	Clerk
Lancement	Public
Base de données	PostgreSQL
Architecture commerciale	Suite hybride
Marché initial	Afrique

Une précision architecturale importante : Clerk sera responsable de l'identité et de l'authentification. Django restera responsable des organisations, des rôles, des permissions, des abonnements, des modules et de toutes les règles métier.

Nous ne devons pas confondre authentification et autorisation. Un utilisateur authentifié n'a pas automatiquement le droit d'accéder aux données d'une entreprise.


# 16. Mon ordre de travail pour passer au code
Je veux que nous avancions avec des livrables vérifiables, et non avec un énorme prompt qui génère tout le projet d'un seul coup.
Prochaine étape : Sprint 0
À réaliser en premier
Préparer les fondations du repository
- Création du repository GitHub ulb-business-suite.
- Configuration pnpm workspaces.
- Initialisation de React + TypeScript.
- Initialisation de Django + DRF.
- Initialisation d'Expo.
- Docker Compose.
- PostgreSQL et Redis.
- Configuration des environnements.
- Premiers tests automatisés.
- Documentation technique initiale.

Livrable attendu

Un projet qui démarre correctement avec une seule procédure documentée et une structure de code propre.

Je te conseille de créer également ces trois environnements Clerk :
- Development : développement local.
- Staging : tests avant publication.
- Production : utilisateurs réels.
Ne partage jamais les clés secrètes entre ces environnements.
Une dernière décision concernant le développement
Je te propose que nous construisions ULB Core comme un véritable projet professionnel : chaque étape doit être documentée, testée, compréhensible par un autre développeur et maintenable.

La prochaine livraison que je te recommande est le Blueprint technique du repository, avec :
- Tous les dossiers et sous-dossiers.
- Les fichiers Django et leurs responsabilités.
- Les modèles et relations PostgreSQL.
- Le fonctionnement exact de Clerk avec Django.
- La configuration Docker.
- Les fichiers .env.example.
- Les premières API.
- Les commandes Windows pour installer et lancer le projet.
- Un README professionnel.
C'est ce Blueprint qui servira de référence à toute l'équipe de développement de ULB Business Suite.