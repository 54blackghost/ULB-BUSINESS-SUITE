# Référence de l'API ULB Core v1

- Base : `/api/v1/`
- Format : JSON uniquement (`Content-Type: application/json`)
- Authentification : `Authorization: Bearer <token de session Clerk>` sur toutes les routes sauf `health` et les webhooks
- Documentation interactive (dev) : `http://localhost:8000/api/docs/` — schéma OpenAPI : `python manage.py spectacular --file openapi.yaml`

## Conventions

| Sujet | Règle |
|---|---|
| Identifiants | UUID v4 |
| Pagination | `?page=N&page_size=M` (max 100) → `{count, next, previous, results}` |
| Champs inconnus | Rejetés (400) — jamais ignorés silencieusement |
| Corrélation | En-tête `X-Request-ID` sur chaque réponse (peut être fourni par le client) |
| Dates | ISO 8601, UTC |
| Montants | Chaînes décimales (`"25000.00"`) + code devise ISO 4217 |

### Format d'erreur (toujours identique)

```json
{
  "error": {
    "code": "seat_limit_reached",
    "message": "Limite d'utilisateurs de votre offre atteinte.",
    "details": { "max_users": 3 },
    "request_id": "620afdaed31140de8ef204b6c3848831"
  }
}
```

| HTTP | Signification |
|---|---|
| 400 | Données invalides (`validation_error`, `details` = erreurs par champ) ou règle métier |
| 401 | Token absent, invalide ou expiré |
| 402 | Paiement requis (`payment_provider_not_configured`) |
| 403 | Membre de l'organisation mais permission insuffisante |
| 404 | Ressource inexistante **ou** organisation dont vous n'êtes pas membre |
| 409 | Conflit d'état (déjà membre, dernier Owner, limite atteinte…) |
| 429 | Limite de débit (`details.retry_after_seconds`) |

## Endpoints

Légende : *permission* = permission RBAC exigée dans l'organisation de l'URL.

### Identité

| Méthode | Route | Permission | Description |
|---|---|---|---|
| GET | `/me/` | authentifié | Profil courant, avec `mfa_enabled` (compte), `session_mfa_verified` (session, d'après le token) et `platform_role` (rôle dans l'équipe ULB ou `null`) |
| POST | `/me/mfa/confirm/` | authentifié | Confirme un second facteur vérifié il y a moins de `MFA_REVERIFY_MINUTES` ; sinon `403 reverification_required` (indice Clerk dans `details`) |
| PATCH | `/me/` | authentifié | Modifier `first_name`, `last_name` (email/mot de passe : dans Clerk) |
| GET | `/me/organizations/` | authentifié | Mes adhésions actives, avec rôle et permissions |

### Organisations

| Méthode | Route | Permission | Description |
|---|---|---|---|
| GET | `/organizations/` | authentifié | Organisations dont je suis membre |
| POST | `/organizations/` | authentifié | Créer (je deviens Owner, offre Starter attribuée) |
| GET | `/organizations/{id}/` | `organization.view` | Détail |
| PATCH | `/organizations/{id}/` | `organization.update` | Modifier |
| DELETE | `/organizations/{id}/` | `organization.delete` (Owner) | Désactiver — corps `{"confirm_slug": "<slug>"}` |
| GET | `/organizations/{id}/dashboard/` | `organization.view` | Synthèse (blocs filtrés selon les permissions) |

### Membres et invitations

| Méthode | Route | Permission | Description |
|---|---|---|---|
| GET | `/organizations/{id}/members/` | `members.view` | Liste paginée |
| POST | `/organizations/{id}/members/invite/` | `members.invite` | `{"email", "role_id"}` |
| PATCH | `/organizations/{id}/members/{member_id}/` | `members.update` | `{"role_id"}` |
| DELETE | `/organizations/{id}/members/{member_id}/` | soi-même, ou `members.remove` | Quitter / retirer |
| GET | `/organizations/{id}/invitations/` | `members.view` | Invitations en attente |
| POST | `/organizations/{id}/invitations/{inv_id}/resend/` | `members.invite` | Nouveau lien (l'ancien est invalidé) |
| POST | `/organizations/{id}/invitations/{inv_id}/revoke/` | `members.invite` | Révoquer |
| POST | `/invitations/preview/` | authentifié | `{"token"}` → organisation, rôle, invitant |
| POST | `/invitations/accept/` | authentifié, email vérifié identique | `{"token"}` |

> Écart volontaire avec le cahier des charges : le token d'invitation circule dans le **corps** des requêtes et non dans l'URL (`/invitations/{token}/`), pour qu'il n'apparaisse jamais dans les logs d'accès ni l'en-tête Referer. Les actions de renvoi / révocation sont placées sous `/organizations/{id}/` pour passer par le contrôle multi-tenant standard.

### Rôles

| Méthode | Route | Permission |
|---|---|---|
| GET | `/permissions/` | authentifié |
| GET | `/organizations/{id}/roles/` | `roles.view` |
| POST | `/organizations/{id}/roles/` | `roles.manage` — `{"name", "description", "permissions": [...]}` |
| PATCH / DELETE | `/organizations/{id}/roles/{role_id}/` | `roles.manage` (rôles personnalisés uniquement) |

### Logiciels (Module Registry)

| Méthode | Route | Permission |
|---|---|---|
| GET | `/modules/`, `/modules/{code}/` | authentifié |
| GET | `/organizations/{id}/modules/` | `modules.view` — avec `is_entitled`, `is_active` |
| POST | `/organizations/{id}/modules/{code}/activate/` | `modules.activate` |
| POST | `/organizations/{id}/modules/{code}/deactivate/` | `modules.activate` |

### Abonnements

| Méthode | Route | Permission |
|---|---|---|
| GET | `/plans/`, `/plans/{code}/` | authentifié |
| GET | `/organizations/{id}/subscription/` | `subscriptions.view` |
| POST | `/organizations/{id}/subscription/checkout/` | `subscriptions.manage` — `{"plan_code"}` |
| POST | `/organizations/{id}/subscription/cancel/` | `subscriptions.manage` |
| GET | `/organizations/{id}/subscription/invoices/` | `billing.view` |

### Notifications et audit

| Méthode | Route | Permission |
|---|---|---|
| GET | `/notifications/?unread=true` | authentifié (les siennes uniquement) — inclut `unread_count` |
| PATCH | `/notifications/{id}/read/` | authentifié |
| POST | `/notifications/read-all/` | authentifié |
| GET | `/organizations/{id}/audit-logs/?action=...` | `audit.view` |

### Contacts

Requiert RelanceFX **ou** TeamBox actif (sinon `403 module_inactive`).

| Méthode | Route | Permission |
|---|---|---|
| GET | `/organizations/{id}/contacts/?q=&archived=true&page=` | `contacts.view` |
| POST | `/organizations/{id}/contacts/?allow_duplicate=true` | `contacts.manage` — `409 contact_duplicate` + `details.existing_id` si doublon |
| GET / PATCH / DELETE | `/organizations/{id}/contacts/{contact_id}/` | `contacts.view` / `contacts.manage` (DELETE = archivage) |

### RelanceFX (préfixe `/organizations/{id}/relancefx/`)

| Méthode | Route | Permission |
|---|---|---|
| GET | `pipeline/` | `relancefx.view` — étapes + opportunités visibles |
| GET | `stats/` | `relancefx.view` |
| GET | `members/` | `relancefx.view` — responsables possibles |
| GET / POST | `stages/` | `relancefx.view` / `relancefx.pipeline` |
| POST | `stages/reorder/` | `relancefx.pipeline` — `{"stage_ids": [...]}` (toutes les étapes) |
| PATCH / DELETE | `stages/{stage_id}/` | `relancefx.pipeline` |
| GET / POST | `leads/?q=&status=&stage=&contact=&owner=me&source_reference=` | `relancefx.view` / `relancefx.manage` — `409 quota_reached` |
| GET / PATCH / DELETE | `leads/{lead_id}/` | `relancefx.view` / `manage` / `manage` + `view_all` |
| POST | `leads/{lead_id}/move/` | `relancefx.manage` — `{"stage_id", "lost_reason"}` |
| GET / POST | `leads/{lead_id}/activities/` | `relancefx.view` / `relancefx.manage` (note) |
| GET / POST | `leads/{lead_id}/followups/` | `relancefx.view` / `relancefx.manage` |
| GET | `followups/?scope=open\|overdue\|today\|upcoming\|done&assignee=all` | `relancefx.view` |
| PATCH / DELETE | `followups/{followup_id}/` | `relancefx.manage` |
| POST | `followups/{followup_id}/complete/` | `relancefx.manage` |

### TeamBox (préfixe `/organizations/{id}/teambox/`)

| Méthode | Route | Permission |
|---|---|---|
| GET | `stats/` | `teambox.view` |
| GET | `agents/` | `teambox.view` |
| GET / POST | `conversations/?status=&assignee=me\|unassigned&channel=&contact=&q=` | `teambox.view` / `teambox.reply` |
| GET / PATCH | `conversations/{conversation_id}/` | `teambox.view` / `teambox.reply` |
| POST | `conversations/{conversation_id}/assign/` | `teambox.reply` (soi-même) · `teambox.assign` (autrui) — `{"user_id": uuid\|null}` |
| GET / POST | `conversations/{conversation_id}/messages/` | `teambox.view` / `teambox.reply` — `direction`: `outbound`, `note`, `inbound` |

Codes d'erreur métier propres aux logiciels : `module_inactive`, `contact_duplicate`, `quota_reached`, `assign_forbidden`, `assignee_invalid`, `assignee_no_access`, `contact_empty`, `stage_in_use`, `stage_kind_required`, `stage_limit`, `stage_order_invalid`, `followup_done` (voir les messages renvoyés par l'API).

### Console d'administration ULB

Préfixe `/platform/`. Réservée à l'équipe ULB : **404** pour toute autre personne. 2FA obligatoire (`403 mfa_required`), et re-vérification de moins de 10 min pour toute écriture (`403 reverification_required`). Guide : [platform-console.md](../modules/platform-console.md).

| Méthode | Route | Permission ULB | Description |
|---|---|---|---|
| GET | `me/` | membre de l'équipe (sans 2FA) | `user_id`, `role`, `role_label`, `permissions`, `mfa_verified`, `mfa_age_minutes` |
| GET | `overview/` | `platform.overview.view` | Statistiques : organisations, utilisateurs, taux de 2FA, abonnements par offre |
| GET | `organizations/?search=&status=&page=` | `platform.organizations.view` | Toutes les organisations (paginé) |
| GET | `organizations/{id}/` | `platform.organizations.view` | Détail : membres, abonnement, logiciels actifs |
| POST | `organizations/{id}/suspend/` | `platform.organizations.manage` | `{"reason"}` : suspension, les membres perdent l'accès |
| POST | `organizations/{id}/reactivate/` | `platform.organizations.manage` | `{"reason"}` |
| POST | `organizations/{id}/subscription/` | `platform.subscriptions.manage` | `{"plan_code", "period_days"?, "reason"}` : attribution d'une offre sans paiement |
| GET | `plans/` | `platform.organizations.view` | Offres actives, y compris non publiques |
| GET | `users/?search=&status=&page=` | `platform.users.view` | Tous les comptes |
| GET | `users/{id}/` | `platform.users.view` | Détail et adhésions |
| POST | `users/{id}/deactivate/` · `reactivate/` | `platform.users.manage` | `{"reason"}` |
| GET / POST | `staff/` | `platform.staff.view` / `platform.staff.manage` | Équipe ULB ; POST `{"email", "role"}` (`support`, `admin`, `owner`) |
| PATCH / DELETE | `staff/{id}/` | `platform.staff.manage` | Changer le rôle `{"role"}` / révoquer l'accès |
| GET | `audit-logs/?scope=platform&organization=&action=` | `platform.audit.view` | Journal d'audit global |

Codes d'erreur propres : `mfa_required`, `reverification_required`, `privilege_escalation`, `self_staff_change`, `self_account_change`, `last_platform_owner`, `already_staff`, `staff_revoked`, `user_not_found`, `email_not_verified`, `organization_not_active`, `organization_already_active`, `plan_not_found`, `free_plan_no_period`, `user_state_unchanged`.

### Système

| Méthode | Route | Description |
|---|---|---|
| GET | `/health/` | Public — `{"status": "ok"}` |
| POST | `/webhooks/clerk/` | Signature Svix obligatoire |

## Exemple

```bash
curl -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"name": "Acme SARL", "country_code": "CI"}' \
     http://localhost:8000/api/v1/organizations/
```

Obtenir un token en dev : dans la console du navigateur connecté au frontend, `await window.Clerk.session.getToken()`.
