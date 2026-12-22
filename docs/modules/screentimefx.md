# ScreenTimeFX — Tâches et temps de l'équipe

> Le responsable voit où en est le travail ; chaque collaborateur déclare son temps lui-même.
> Pas de surveillance : ni capture d'écran, ni relevé d'activité, d'applications ou de sites.

Code : [apps/backend/apps/screentimefx](../../apps/backend/apps/screentimefx) · Interface : [ScreenTimeFXPages.jsx](../../apps/web/src/pages/screentimefx/ScreenTimeFXPages.jsx) · Tests : [test_screentimefx.py](../../apps/backend/tests/test_screentimefx.py), [worktime.test.js](../../apps/web/src/lib/worktime.test.js) · Décision : [ADR-010](../architecture/decisions/ADR-010-temps-declare-sans-surveillance.md)

## Fonctionnalités (V1)

| Écran | Route web | Contenu |
|---|---|---|
| Minuteur | toutes les pages ScreenTimeFX | Démarrer (projet, tâche, note) / arrêter ; temps écoulé en direct |
| Aujourd'hui | `/apps/screentimefx` | Mes tâches ouvertes, en retard, à rendre cette semaine, mon temps du jour et de la semaine ; **vue d'équipe** (avec `view_all`) : tâches par statut, en retard, non attribuées, temps déclaré et charge par collaborateur, temps par projet |
| Projets | `/apps/screentimefx/projects` | Cartes des projets (tâches ouvertes / terminées, membres), archivés, création (nom, description, couleur, responsable, collaborateurs) |
| Tableau | `/apps/screentimefx/projects/:id` | **Kanban** À faire / En cours / À valider / Terminée, glisser-déposer (liste déroulante sur mobile), ajout rapide, membres, modifier / archiver / supprimer |
| Tâches | `/apps/screentimefx/tasks` | Liste filtrable : attribuées à moi / non attribuées / tout le monde, projet, statut, en retard |
| Fiche tâche | `/apps/screentimefx/tasks/:id` | Titre, description, statut, priorité, attribution, échéance, estimation ; temps passé vs estimé ; commentaires ; temps déclarés ; minuteur et saisie |
| Feuille de temps | `/apps/screentimefx/timesheet[?user=<id>]` | Semaine (lundi → dimanche) par projet / tâche et par jour, total vs semaine de référence, mes saisies (modifier, supprimer) |
| Rapports | `/apps/screentimefx/reports` | Temps par collaborateur, projet ou tâche (avec estimation) sur une période ; export CSV |
| Paramètres | `/apps/screentimefx/settings` | Journée de référence, verrouillage des temps |

## Projets et visibilité

- Sans `screentimefx.view_all`, on ne voit **que les projets dont on est membre ou responsable**, leurs
  tâches, et **uniquement ses propres temps**. Tout le reste répond 404.
- Le créateur et le responsable sont membres d'office. Ajouter quelqu'un : membre actif de l'organisation
  ayant accès à ScreenTimeFX (`assignee_invalid` / `assignee_no_access` sinon).
- Retirer un membre libère ses tâches ouvertes du projet (audité) ; le responsable ne peut pas être retiré
  (`member_is_owner`).
- **Archivé** = lecture seule : ni tâche, ni commentaire, ni temps (`409 project_archived`).
- Suppression seulement si aucun temps n'y est rattaché (`409 project_has_time`) : sinon on archive.

## Tâches

- Statuts `todo` → `in_progress` → `review` → `done` ; passer à « Terminée » horodate et signe
  (`completed_at`, `completed_by`), notifie le créateur et publie `task.completed`. Revenir en arrière
  efface ces informations.
- **Attribution** : chacun peut s'attribuer une tâche ou la laisser libre ; l'attribuer ou la retirer à
  quelqu'un d'autre demande `screentimefx.manage` (`403 assign_forbidden`). La personne est ajoutée au
  projet si besoin et notifiée.
- Le déplacement sur le tableau (`move/`) renumérote la colonne : l'ordre est partagé par toute l'équipe.
- Suppression (`manage`) refusée si du temps est rattaché (`409 task_has_time`) ; auditée.
- Commentaires : notifient l'attributaire et le créateur.

## Temps déclaré

| Règle | Erreur |
|---|---|
| Seul l'**auteur** crée, modifie ou supprime son temps ; un responsable le consulte mais ne le réécrit pas | `403 time_entry_not_owner` (responsable) / `404` (collègue) |
| Pas de temps dans le futur | `400 invalid_dates` |
| Au-delà de `time_lock_days` jours (14 par défaut, 0 = jamais), un temps n'est plus ni ajouté, ni modifié, ni supprimé | `409 time_locked` |
| 24 h maximum par personne et par jour, contrôlé sous verrou | `400 daily_limit_exceeded` (`details.remaining`) |
| La tâche doit appartenir au projet indiqué | `400 task_project_mismatch` |
| Un seul minuteur en cours par personne (contrainte en base) | `409 timer_running` |

- **Minuteur** : la durée (arrondie à la minute, 1 minimum) est imputée au **jour de démarrage**, plafonnée
  au temps restant sur cette journée. Un minuteur oublié au-delà de la période modifiable, ou sur une
  journée déjà pleine, est **abandonné** (rien n'est imputé) et l'erreur est renvoyée.
- Les minuteurs en cours ne comptent dans aucun total.
- Supprimer un temps est audité (date, durée, projet). Les temps ne sont pas modifiables depuis l'admin Django.
- Chaque temps enregistré publie `time.logged` (préparation d'une facturation du temps passé).

## Interconnexion

- `member.removed` (Core) : la personne est retirée des projets, ses tâches ouvertes redeviennent
  « non attribuées », son minuteur est abandonné, ses projets n'ont plus de responsable ; **ses temps
  passés sont conservés**. L'adhésion est revérifiée dans l'organisation de l'événement.
- Événements émis : `project.created`, `task.created`, `task.completed`, `time.logged`.

## Export CSV

`GET exports/time.csv?from=&to=&user=&project=` (`screentimefx.export`, 30/heure, **audité**) : temps du
périmètre visible (toute l'équipe avec `view_all`, sinon les siens), `;`, BOM UTF-8, heures à virgule
décimale, cellules neutralisées contre l'injection de formules (`common/spreadsheet.py`, partagé avec CountFX).

## Permissions

| Permission | Owner / Admin | Manager | Accountant | Marketer / Sales / Employee |
|---|---|---|---|---|
| `screentimefx.view` | ✓ | ✓ | ✓ | ✓ |
| `screentimefx.work` (tâches, commentaires, son temps) | ✓ | ✓ | ✓ | ✓ |
| `screentimefx.manage` (projets, membres, attribution, suppression, paramètres) | ✓ | ✓ | — | — |
| `screentimefx.view_all` (tous les projets, temps de l'équipe) | ✓ | ✓ | ✓ | — |
| `screentimefx.export` | ✓ | ✓ | ✓ | — |

ScreenTimeFX est inclus dans l'offre **Suite complète**.

## Limites connues (V1)

- Pas de rappels d'échéance programmés (pas de planificateur à cette étape) : seules les notifications
  immédiates (attribution, fin de tâche, commentaire) existent.
- Pas de sous-tâches, d'étiquettes, de pièces jointes ni de dépendances entre tâches.
- Un minuteur qui traverse minuit est imputé en entier au jour de démarrage.
- Pas de validation hiérarchique des feuilles de temps ni de facturation du temps vers BillFX
  (l'événement `time.logged` la prépare).
