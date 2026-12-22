# Double authentification (2FA / MFA)

La double authentification protège un compte même si son mot de passe est volé : en plus du mot de passe, il faut un code à usage unique généré par une application sur le téléphone (Google Authenticator, Microsoft Authenticator, Authy…), ou un code de secours.

## Principe : Clerk enrôle, le backend exige

| Responsabilité | Qui | Où |
|---|---|---|
| Enrôlement (QR code TOTP, codes de secours), saisie du code à la connexion | Clerk | Composants `<SignIn>` et `<UserProfile>` |
| **Décision d'accès** | Backend Django | [apps/identity/mfa.py](../../apps/backend/apps/identity/mfa.py) |
| Fenêtre de re-vérification avant une action sensible | Clerk (`useReverification`) | [apps/web/src/lib/stepUp.js](../../apps/web/src/lib/stepUp.js) |

Le backend ne fait **jamais** confiance au frontend. Il lit la preuve dans le token de session signé par Clerk : le claim `fva` (*factor verification age*), présent par défaut dans les tokens v2.

```
fva = [minutes depuis le 1er facteur, minutes depuis le 2nd facteur]
fva[1] = -1  →  aucun second facteur vérifié dans cette session
```

Un token sans `fva`, ou avec une valeur mal formée, est traité comme « pas de second facteur » : refus par défaut.

## Les trois niveaux d'exigence

| Niveau | Fonction | Réponse en cas d'échec | Interface |
|---|---|---|---|
| Session vérifiée en 2FA | `require_mfa` | `403 mfa_required` | Écran « Double authentification requise » avec un lien vers `/account/security` |
| Second facteur **récent** (≤ N min) | `require_recent_mfa` | `403 reverification_required` + indice Clerk dans `details` | La fenêtre Clerk demande un code, puis l'action est rejouée automatiquement |
| Information | `has_verified_mfa` | — | `GET /me/` → `session_mfa_verified` |

## Où la 2FA est exigée

| Périmètre | Règle | Réglage |
|---|---|---|
| **Console d'administration ULB** (`/platform`) | Toujours obligatoire. Lecture : second facteur vérifié depuis moins de 12 h. Toute écriture : moins de 10 min. | `PLATFORM_MFA_MAX_AGE_MINUTES`, `PLATFORM_MFA_RECENT_MINUTES` |
| **Une organisation** | Si son Owner active « Double authentification obligatoire » (Paramètres > Sécurité), chaque membre doit avoir une session vérifiée en 2FA pour accéder à ses données | `Organization.require_mfa` |
| **Toute la plateforme** | Si activé, 2FA obligatoire pour toutes les organisations | `MFA_REQUIRED_FOR_ALL=true` |
| Retirer l'obligation d'une organisation | Owner uniquement, re-vérification de moins de 10 min | `MFA_REVERIFY_MINUTES` |

Garde-fous sur la politique d'organisation :

- Seul un **Owner** peut la modifier (`403 owner_only`).
- Pour **l'activer**, l'Owner doit lui-même avoir une session vérifiée en 2FA. Sinon il s'enfermerait dehors avec toute son équipe.
- Elle ne peut pas être activée à la création de l'organisation.
- La liste « mes organisations » (`GET /me/organizations/`) reste accessible : l'interface peut expliquer à un membre bloqué ce qu'il doit faire.

## Configuration Clerk (à faire une fois par instance)

Dans le [Dashboard Clerk](https://dashboard.clerk.com), pour **chaque** instance (développement, production) :

1. Rubrique **User & authentication**, section **Multi-factor** : activez **Authenticator application (TOTP)** et **Backup codes**. Les SMS sont déconseillés (vulnérables au détournement de carte SIM).
2. Vérifiez que l'instance émet des **tokens de session v2**. C'est le cas par défaut pour les instances récentes, et seuls les tokens v2 contiennent `fva`.
3. Recommandé : **Webhooks** → endpoint `https://<api>/api/v1/webhooks/clerk/` avec les événements `user.created`, `user.updated` et `user.deleted`. Le champ `two_factor_enabled` est alors recopié dans `User.mfa_enabled`, ce qui sert aux statistiques et aux badges « 2FA / Sans 2FA » de la console. Ce champ n'est qu'**indicatif** : aucune décision d'accès ne repose dessus.

## Parcours utilisateur

1. L'utilisateur ouvre **Sécurité du compte** (menu latéral, ou bandeau « Protégez votre compte »).
2. Il ajoute une application d'authentification dans le composant Clerk (*Sécurité > Vérification en deux étapes*) et conserve ses codes de secours.
3. La session déjà ouverte n'a pas encore de preuve de second facteur. Il clique donc sur **« Confirmer avec mon code 2FA »** (`POST /me/mfa/confirm/`), saisit un code dans la fenêtre Clerk, et la session est « élevée ».
4. Aux connexions suivantes, Clerk demande le code automatiquement.

## Dépannage

| Symptôme | Cause probable |
|---|---|
| La console reste sur « Double authentification requise » alors que la 2FA est active | Session ouverte avant l'activation : utilisez « Confirmer avec mon code 2FA » ou reconnectez-vous. Si cela persiste, vérifiez que les tokens sont en v2 (claim `fva`). |
| L'option 2FA n'apparaît pas dans *Sécurité du compte* | La MFA n'est pas activée dans le Dashboard Clerk de cette instance. Pour le vérifier sans secret : `GET https://<frontend-api>/v1/environment` → `user_settings.attributes.authenticator_app.enabled` doit valoir `true`. Rechargez la page après l'activation. |
| « Vérification annulée : action non effectuée » | La fenêtre de code a été fermée : l'action n'a pas été exécutée, recommencez. |
| Un employé a perdu son téléphone | Il utilise un code de secours. À défaut, un administrateur réinitialise ses facteurs depuis la fiche de l'utilisateur dans le Dashboard Clerk (*Users*). Retirez temporairement son accès à la console si vous avez un doute. |

## Tests

`tests/test_mfa.py` couvre : lecture de `fva`, confirmation de session, politique par organisation, garde-fous Owner, politique globale et synchronisation webhook. `tests/test_platform_admin.py` couvre : token sans `fva`, `fva` mal formé, preuve trop ancienne et re-vérification avant écriture.
