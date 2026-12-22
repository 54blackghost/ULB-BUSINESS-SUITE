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

Requiert RelanceFX, TeamBox **ou** BillFX actif (sinon `403 module_inactive`).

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

### BillFX (préfixe `/organizations/{id}/billfx/`)

Requiert BillFX actif. Détails métier : [docs/modules/billfx.md](../modules/billfx.md). Aucun montant, statut ni
numéro n'est accepté en écriture (champ inconnu → `400`).

| Méthode | Route | Permission |
|---|---|---|
| GET | `stats/` | `billfx.view` |
| GET | `members/` | `billfx.view` — responsables possibles |
| GET / PATCH | `settings/` | `billfx.view` / `billfx.settings` — préfixes `^[A-Z0-9]{1,10}$` distincts |
| GET / POST | `products/?q=&archived=true` | `billfx.view` / `billfx.manage` |
| PATCH | `products/{product_id}/` | `billfx.manage` (`is_archived` pour archiver) |
| GET / POST | `documents/?kind=&status=&contact=&q=&source_reference=&owner=me&overdue=true` | `billfx.view` / `billfx.manage` — `kind`: `quote` ou `invoice` ; `lines` : 1 à 100 |
| GET / PATCH / DELETE | `documents/{document_id}/` | `billfx.view` / `manage` / `manage` — brouillons uniquement (`409 document_locked`) |
| POST | `documents/{id}/send/` · `accept/` · `decline/` | `billfx.manage` — devis |
| POST | `documents/{id}/convert/` | `billfx.manage` — renvoie la **facture brouillon** créée |
| POST | `documents/{id}/issue/` | `billfx.manage` — numéro définitif ; `409 quota_reached` |
| POST | `documents/{id}/cancel/` | `billfx.cancel` — `{"reason"}` ; renvoie l'**avoir** (201) ; `409 invoice_has_payments` |
| POST | `documents/{id}/duplicate/` | `billfx.manage` — renvoie le nouveau brouillon |
| GET / POST | `documents/{id}/payments/` | `billfx.view` / `billfx.payments` — `{"amount","method","paid_on","reference","notes"}` ; `400 payment_exceeds_balance` |
| GET | `payments/?method=&voided=true` | `billfx.view` |
| POST | `payments/{payment_id}/void/` | `billfx.payments` — `{"reason"}` |

### CountFX (préfixe `/organizations/{id}/countfx/`)

Requiert CountFX actif. Détails métier : [docs/modules/countfx.md](../modules/countfx.md). Aucun numéro, statut,
total ni auteur n'est accepté en écriture (champ inconnu → `400`). Périodes : `from` / `to` au format
`AAAA-MM-JJ` (par défaut : exercice en cours ; 10 ans maximum, sinon `400 invalid_dates`).

| Méthode | Route | Permission |
|---|---|---|
| GET | `dashboard/` | `countfx.view` |
| GET / PATCH | `settings/` | `countfx.view` / `countfx.settings` — `{"lock_date","fiscal_year_start_month","sales_account_id"}` ; `403 period_reopen_forbidden`, `409 drafts_in_period` |
| GET | `journals/` | `countfx.view` |
| GET / POST | `accounts/?q=&class=&active=true` | `countfx.view` / `countfx.settings` — liste complète, non paginée ; `{"code","name"}` |
| PATCH | `accounts/{account_id}/` | `countfx.settings` — `{"name","is_active"}` ; `409 account_required` |
| GET | `accounts/{account_id}/ledger/?from=&to=` | `countfx.view` — grand livre (2 000 lignes max, `truncated`) |
| GET / POST | `entries/?journal=&status=&source=&from=&to=&q=` | `countfx.view` / `countfx.manage` — `{"journal_id","date","label","reference","lines":[{"account_id","label","debit","credit"}]}` (1 à 100 lignes) |
| GET / PATCH / DELETE | `entries/{entry_id}/` | `countfx.view` / `manage` / `manage` — brouillons uniquement (`409 entry_locked`) |
| POST | `entries/{entry_id}/post/` | `countfx.manage` — `400 entry_empty`, `400 entry_unbalanced`, `409 account_inactive`, `409 period_locked` |
| POST | `entries/{entry_id}/reverse/` | `countfx.reverse` — `{"date"}` ; renvoie la contre-passation (201) ; `409 already_reversed`, `409 entry_managed_by_billfx` |
| POST | `expenses/` | `countfx.manage` — `{"date","label","supplier","account_id","amount","tax_amount","payment_method","reference"}` (`payment_method` : `unpaid` ou moyen de paiement) |
| GET | `unposted/` | `countfx.view` — opérations BillFX non comptabilisées |
| POST | `unposted/{id}/resolve/` | `countfx.manage` |
| POST | `sync/billfx/` | `countfx.manage` — rattrapage idempotent (10/heure) ; renvoie `{"posted","skipped","unposted"}` |
| GET | `reports/trial-balance/?from=&to=` | `countfx.view` |
| GET | `reports/income-statement/?from=&to=` | `countfx.view` |
| GET | `exports/entries.csv?from=&to=` | `countfx.export` — `text/csv` en pièce jointe (30/heure, audité) |

### ScreenTimeFX (préfixe `/organizations/{id}/screentimefx/`)

Requiert ScreenTimeFX actif. Détails métier : [docs/modules/screentimefx.md](../modules/screentimefx.md). Aucun
auteur, horodatage, position ni statut de minuteur n'est accepté en écriture (champ inconnu → `400`). Sans
`screentimefx.view_all`, les projets d'autrui et les temps des collègues répondent **404**.

| Méthode | Route | Permission |
|---|---|---|
| GET | `dashboard/` | `view` — section `team` seulement avec `view_all` ; inclut le minuteur en cours |
| GET / PATCH | `settings/` | `view` / `manage` — `{"workday_minutes","time_lock_days"}` |
| GET | `members/` | `view` — collaborateurs ayant accès au logiciel |
| GET / POST | `projects/?status=active\|archived&q=` | `view` / `manage` — `{"name","description","color","owner_id","member_ids"}` |
| GET / PATCH / DELETE | `projects/{project_id}/` | `view` / `manage` / `manage` — `status` pour archiver ; `409 project_has_time` |
| GET | `projects/{project_id}/board/` | `view` — colonnes `todo`, `in_progress`, `review`, `done` (50 dernières) |
| GET / POST | `projects/{project_id}/members/` | `view` / `manage` — `{"user_id"}` |
| DELETE | `projects/{project_id}/members/{user_id}/` | `manage` — `409 member_is_owner` |
| POST | `projects/{project_id}/tasks/` | `work` — `{"title","description","status","priority","assignee_id","due_date","estimate_minutes"}` |
| GET | `tasks/?project=&assignee=me\|unassigned\|{uuid}&status=&priority=&open=true&overdue=true&q=` | `view` |
| GET / PATCH / DELETE | `tasks/{task_id}/` | `view` / `work` / `manage` — `403 assign_forbidden`, `409 project_archived`, `409 task_has_time` |
| POST | `tasks/{task_id}/move/` | `work` — `{"status","position"}` |
| GET / POST | `tasks/{task_id}/comments/` | `view` / `work` — `{"body"}` |
| GET / POST | `time-entries/?user=me\|{uuid}&project=&task=&from=&to=` | `view` / `work` — `{"project_id","task_id","date","minutes","note"}` ; `400 daily_limit_exceeded`, `409 time_locked` |
| PATCH / DELETE | `time-entries/{entry_id}/` | `work` — auteur uniquement (`403 time_entry_not_owner`) |
| GET | `timer/` | `view` — minuteur en cours ou `null` |
| POST | `timer/start/` · `timer/stop/` | `work` — `{"project_id","task_id","note"}` ; `409 timer_running`, `404 timer_not_running` |
| GET | `timesheet/?week=AAAA-MM-JJ&user=` | `view` — autrui avec `view_all` seulement |
| GET | `reports/time/?from=&to=&group_by=member\|project\|task&user=&project=` | `view` — périmètre visible (`scope` : `me` ou `team`) |
| GET | `exports/time.csv?from=&to=&user=&project=` | `export` — 30/heure, audité |

Codes d'erreur métier propres aux logiciels : `module_inactive`, `contact_duplicate`, `quota_reached`, `assign_forbidden`, `assignee_invalid`, `assignee_no_access`, `contact_empty`, `stage_in_use`, `stage_kind_required`, `stage_limit`, `stage_order_invalid`, `followup_done`, `entry_locked`, `entry_unbalanced`, `period_locked`, `already_reversed`, `account_required`, `project_archived`, `time_locked`, `daily_limit_exceeded`, `timer_running`, `time_entry_not_owner` (voir les messages renvoyés par l'API).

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
