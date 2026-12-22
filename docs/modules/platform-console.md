# Console d'administration ULB (`/platform`)

Espace réservé à **l'équipe ULB** (vous et vos employés) pour administrer la plateforme : toutes les organisations clientes, tous les comptes, les offres, l'équipe elle-même et le journal d'audit global.

> Ne pas confondre avec les rôles d'organisation (Owner, Admin… d'une entreprise cliente). Être Owner de son entreprise ne donne **aucun** accès à la console.

Code : backend [apps/platform/](../../apps/backend/apps/platform/), frontend [apps/web/src/pages/platform/](../../apps/web/src/pages/platform/).

## Mise en route

1. **Activez la MFA dans Clerk** (voir [mfa.md](../security/mfa.md)) : la console l'exige sans exception.
2. Connectez-vous **une fois** à ULB avec votre compte, pour qu'il soit créé.
3. Sur le serveur, désignez-vous Propriétaire :
   ```bash
   cd apps/backend
   .venv\Scripts\python manage.py platform_owner --email vous@exemple.com
   ```
   Si la commande répond « Aucun compte actif pour cet email », votre compte local n'a pas encore récupéré son profil Clerk : vérifiez `CLERK_SECRET_KEY`, puis lancez `python manage.py sync_clerk_profiles`.
   C'est la seule manière de créer un accès sans Propriétaire existant, et elle exige un accès au serveur. L'opération est tracée (`platform.staff.bootstrapped`).
4. Dans l'application : **Sécurité du compte** → activez la 2FA → **Confirmer avec mon code 2FA**.
5. Le lien **Console ULB** apparaît dans le menu (ou ouvrez `/platform`).

### Donner un accès à un employé

1. L'employé crée son compte ULB avec son adresse professionnelle et la vérifie.
2. Console → **Équipe ULB** → **Ajouter un membre** : email + rôle.
3. L'employé reçoit une notification. Il active sa 2FA, puis ouvre la console.

Un accès retiré est **révoqué**, pas supprimé : l'historique (qui, quand, accordé par qui) reste visible. Il peut être réaccordé plus tard.

## Rôles de l'équipe ULB

| Droit | Support | Administrateur | Propriétaire |
|---|:-:|:-:|:-:|
| Vue d'ensemble, organisations, utilisateurs (lecture) | ✔ | ✔ | ✔ |
| Suspendre / réactiver une organisation | | ✔ | ✔ |
| Attribuer une offre (sans paiement en ligne) | | ✔ | ✔ |
| Désactiver / réactiver un compte utilisateur | | ✔ | ✔ |
| Voir l'équipe ULB, journal d'audit global | | ✔ | ✔ |
| Gérer l'équipe ULB | | Support uniquement | Tous les rôles |

Source de vérité : [apps/platform/catalog.py](../../apps/backend/apps/platform/catalog.py).

## Règles de sécurité (vérifiées côté serveur et testées)

- **Invisible pour les autres** : toute route `/api/v1/platform/…` répond **404** à un utilisateur hors de l'équipe, et 401 sans authentification.
- **2FA obligatoire** : sans second facteur vérifié dans la session → `403 mfa_required`. Seule exception, `GET /platform/me/`, pour que l'interface puisse expliquer quoi faire.
- **Re-vérification avant toute écriture** : le second facteur doit dater de moins de 10 minutes. Sinon la fenêtre Clerk demande un code, puis l'action est rejouée.
- **Anti-escalade** : on ne gère que des rôles strictement inférieurs au sien. Le Propriétaire gère tout. Personne ne modifie son propre accès ni son propre compte.
- **Au moins un Propriétaire actif**, en permanence (verrou de ligne contre les actions concurrentes).
- **Seuls des comptes existants et vérifiés** peuvent recevoir un accès : jamais une adresse dont personne n'a prouvé la possession.
- **Actions motivées** : suspension, réactivation, attribution d'offre et désactivation de compte exigent un motif (5 à 500 caractères), conservé dans l'audit.
- **Audit `platform.*`** pour chaque action : acteur, rôle ULB, IP, motif, `request_id`. Le journal est en ajout seul.
- **Pas d'usurpation d'identité** (« se connecter en tant que ») : volontairement absent.

## Effets des actions

| Action | Effet |
|---|---|
| Suspendre une organisation | Statut `suspended` : tous ses membres reçoivent 404 sur ses données, immédiatement. Owners et Admins notifiés. Données conservées. |
| Réactiver | Retour à `active` (y compris une organisation désactivée par son propriétaire). |
| Attribuer une offre | L'abonnement vivant est clôturé et remplacé par un abonnement `active`. La durée est au choix (1 à 3650 jours), sinon c'est celle de l'offre. Les offres non publiques (sur mesure) sont autorisées. Les logiciels hors offre sont désactivés. |
| Désactiver un compte | Toutes ses requêtes reçoivent 401. Le compte Clerk n'est pas supprimé : la réactivation reste possible. |

## API

Préfixe `/api/v1/platform/`. Détail dans [docs/api](../api/README.md#console-dadministration-ulb).
