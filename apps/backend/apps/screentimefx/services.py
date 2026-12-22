"""
Services ScreenTimeFX : projets, membres, tâches, commentaires et temps déclarés.

Règles de visibilité :
- `screentimefx.view_all` : tous les projets, toutes les tâches, les temps de toute l'équipe ;
- sinon : uniquement les projets dont on est membre ou responsable (et leurs tâches),
  et uniquement ses propres temps.
Toute ressource hors périmètre est traitée comme inexistante (404).

Règles d'intégrité du temps :
- seul l'auteur saisit, modifie ou supprime un temps (un responsable consulte, ne réécrit pas) ;
- pas de date future ; au-delà de `time_lock_days` jours, le temps est figé ;
- 24 h maximum par personne et par jour (contrôle sous verrou) ;
- un seul minuteur en cours par personne (contrainte en base).
"""

from __future__ import annotations

from datetime import date as date_type
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Max, Q, Sum
from django.utils import timezone

from apps.access.permissions import has_perm
from apps.audit.services import record
from apps.events.publisher import publish
from apps.notifications.services import notify
from apps.organizations.services import resolve_assignee
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from .models import MAX_DAY_MINUTES, Project, ProjectMember, ScreenTimeSettings, Task, TaskComment, TimeEntry

MODULE = "screentimefx"
VIEW_ALL = "screentimefx.view_all"
MANAGE = "screentimefx.manage"
TASK_LINK = "/apps/screentimefx/tasks/{id}"


def today_for(organization) -> date_type:
    return timezone.localdate(timezone=ZoneInfo(organization.timezone))


def _local_date(organization, moment) -> date_type:
    return timezone.localtime(moment, ZoneInfo(organization.timezone)).date()


# --------------------------------------------------------------------------- #
# Paramètres
# --------------------------------------------------------------------------- #
def get_settings(organization, *, lock: bool = False) -> ScreenTimeSettings:
    obj, _ = ScreenTimeSettings.objects.get_or_create(organization=organization)
    if lock:
        obj = ScreenTimeSettings.objects.select_for_update().get(pk=obj.pk)
    return obj


@transaction.atomic
def update_settings(membership, data: dict, request=None) -> ScreenTimeSettings:
    obj = get_settings(membership.organization, lock=True)
    before = {field: getattr(obj, field) for field in data}
    for field, value in data.items():
        setattr(obj, field, value)
    obj.full_clean()
    obj.save()
    record("screentimefx.settings_updated", actor=membership.user, organization=membership.organization,
           resource_type="screentimefx_settings", resource_id=obj.id,
           metadata={"before": before, "after": dict(data)}, request=request)
    return obj


# --------------------------------------------------------------------------- #
# Projets et membres
# --------------------------------------------------------------------------- #
def visible_projects(membership):
    qs = Project.objects.filter(organization=membership.organization).select_related("owner")
    if not has_perm(membership, VIEW_ALL):
        member_of = ProjectMember.objects.filter(user=membership.user).values("project_id")
        qs = qs.filter(Q(id__in=member_of) | Q(owner=membership.user))
    return qs


def get_project(membership, project_id) -> Project:
    project = visible_projects(membership).filter(id=project_id).first()
    if project is None:
        raise NotFoundError("Projet introuvable.", code="project_not_found")
    return project


def _assert_project_open(project: Project) -> None:
    if project.status == Project.Status.ARCHIVED:
        raise ConflictError("Ce projet est archivé : il est en lecture seule.", code="project_archived")


def _resolve_member(organization, user_id):
    """La personne doit être membre ACTIF de l'organisation et avoir accès à ScreenTimeFX."""
    return resolve_assignee(organization, user_id, permission="screentimefx.view")


def _ensure_member(project: Project, user) -> bool:
    _, created = ProjectMember.objects.get_or_create(project=project, user=user)
    return created


def project_members(project: Project):
    from apps.identity.models import User

    ids = list(project.memberships.values_list("user_id", flat=True))
    return User.objects.filter(id__in=ids).order_by("first_name", "last_name", "email")


@transaction.atomic
def create_project(membership, data: dict, request=None) -> Project:
    org = membership.organization
    owner = _resolve_member(org, data["owner_id"]) if data.get("owner_id") else membership.user
    project = Project(organization=org, name=data["name"], description=data.get("description", ""),
                      color=data.get("color") or "#6366f1", owner=owner, created_by=membership.user)
    project.full_clean()
    project.save()
    users = {membership.user.id: membership.user, owner.id: owner}
    for user_id in data.get("member_ids", []):
        user = _resolve_member(org, user_id)
        users[user.id] = user
    for user in users.values():
        _ensure_member(project, user)
        if user.id != membership.user.id:
            notify(user, "Nouveau projet", f"Vous avez été ajouté au projet « {project.name} ».", organization=org,
                   link=f"/apps/screentimefx/projects/{project.id}")
    record("screentimefx.project_created", actor=membership.user, organization=org, resource_type="project",
           resource_id=project.id, metadata={"name": project.name}, request=request)
    publish("project.created", {"project_id": str(project.id), "name": project.name, "owner_id": str(owner.id)},
            organization_id=org.id)
    return project


@transaction.atomic
def update_project(membership, project: Project, data: dict, request=None) -> Project:
    data = dict(data)
    previous_status = project.status
    if "owner_id" in data:
        project.owner = _resolve_member(project.organization, data.pop("owner_id"))
        _ensure_member(project, project.owner)
    for field, value in data.items():
        setattr(project, field, value)
    project.full_clean()
    project.save()
    if project.status != previous_status:
        record(f"screentimefx.project_{'archived' if project.status == Project.Status.ARCHIVED else 'restored'}",
               actor=membership.user, organization=project.organization, resource_type="project",
               resource_id=project.id, metadata={"name": project.name}, request=request)
    return project


@transaction.atomic
def delete_project(membership, project: Project, request=None) -> None:
    if project.time_entries.exists():
        raise ConflictError("Des temps sont rattachés à ce projet : archivez-le plutôt.", code="project_has_time")
    record("screentimefx.project_deleted", actor=membership.user, organization=project.organization,
           resource_type="project", resource_id=project.id,
           metadata={"name": project.name, "tasks": project.tasks.count()}, request=request)
    project.delete()


@transaction.atomic
def add_project_member(membership, project: Project, user_id, request=None):
    user = _resolve_member(project.organization, user_id)
    if _ensure_member(project, user):
        if user.id != membership.user.id:
            notify(user, "Nouveau projet", f"Vous avez été ajouté au projet « {project.name} ».",
                   organization=project.organization, link=f"/apps/screentimefx/projects/{project.id}")
        record("screentimefx.member_added", actor=membership.user, organization=project.organization,
               resource_type="project", resource_id=project.id, metadata={"user_id": str(user.id)}, request=request)
    return user


@transaction.atomic
def remove_project_member(membership, project: Project, user_id, request=None) -> None:
    link = project.memberships.filter(user_id=user_id).first()
    if link is None:
        raise NotFoundError("Ce collaborateur n'est pas membre du projet.", code="member_not_found")
    if project.owner_id and str(project.owner_id) == str(user_id):
        raise ConflictError("Le responsable du projet ne peut pas en être retiré : changez d'abord de responsable.",
                            code="member_is_owner")
    link.delete()
    unassigned = _unassign_open_tasks(project.tasks.all(), user_id)
    record("screentimefx.member_removed", actor=membership.user, organization=project.organization,
           resource_type="project", resource_id=project.id,
           metadata={"user_id": str(user_id), "unassigned_tasks": unassigned}, request=request)


def _unassign_open_tasks(tasks, user_id) -> int:
    return tasks.filter(assignee_id=user_id).exclude(status=Task.Status.DONE).update(assignee=None)


def forget_member(organization, user_id) -> None:
    """Un collaborateur quitte l'organisation : retiré des projets, ses tâches ouvertes sont libérées.
    Ses temps passés sont conservés (historique de l'entreprise)."""
    ProjectMember.objects.filter(project__organization=organization, user_id=user_id).delete()
    _unassign_open_tasks(Task.objects.filter(organization=organization), user_id)
    Project.objects.filter(organization=organization, owner_id=user_id).update(owner=None)
    TimeEntry.objects.filter(organization=organization, user_id=user_id, started_at__isnull=False,
                             ended_at__isnull=True).delete()


# --------------------------------------------------------------------------- #
# Tâches
# --------------------------------------------------------------------------- #
def visible_tasks(membership):
    return (Task.objects.filter(organization=membership.organization,
                                project_id__in=visible_projects(membership).values("id"))
            .select_related("project", "assignee"))


def get_task(membership, task_id) -> Task:
    task = visible_tasks(membership).filter(id=task_id).first()
    if task is None:
        raise NotFoundError("Tâche introuvable.", code="task_not_found")
    return task


def _resolve_task_assignee(membership, project: Project, assignee_id):
    """
    S'attribuer une tâche : tout collaborateur du projet. L'attribuer à quelqu'un d'autre :
    `screentimefx.manage` (la personne est alors ajoutée au projet si besoin).
    """
    if assignee_id is None:
        return None
    if str(assignee_id) == str(membership.user.id):
        _ensure_member(project, membership.user)
        return membership.user
    if not has_perm(membership, MANAGE):
        raise ForbiddenError("Vous ne pouvez attribuer une tâche qu'à vous-même.", code="assign_forbidden")
    user = _resolve_member(project.organization, assignee_id)
    _ensure_member(project, user)
    return user


def _next_position(project: Project, status: str) -> int:
    current = project.tasks.filter(status=status).aggregate(m=Max("position"))["m"]
    return 0 if current is None else current + 1


def _notify_assignee(membership, task: Task) -> None:
    if task.assignee_id and task.assignee_id != membership.user.id:
        notify(task.assignee, "Tâche attribuée", f"{task.title} — {task.project.name}",
               organization=task.project.organization, link=TASK_LINK.format(id=task.id))


def _apply_status(membership, task: Task, status: str) -> bool:
    """Change le statut ; renvoie True si la tâche vient d'être terminée."""
    if status == task.status:
        return False
    just_done = status == Task.Status.DONE
    task.status = status
    if just_done:
        task.completed_at = timezone.now()
        task.completed_by = membership.user
    else:
        task.completed_at = None
        task.completed_by = None
    return just_done


def _after_completion(membership, task: Task) -> None:
    if task.created_by_id and task.created_by_id != membership.user.id:
        notify(task.created_by, "Tâche terminée", f"{task.title} — {task.project.name}",
               organization=task.project.organization, link=TASK_LINK.format(id=task.id))
    publish("task.completed", {"task_id": str(task.id), "project_id": str(task.project_id),
                               "completed_by": str(membership.user.id)}, organization_id=task.organization_id)


@transaction.atomic
def create_task(membership, project: Project, data: dict) -> Task:
    _assert_project_open(project)
    status = data.get("status") or Task.Status.TODO
    task = Task(organization=project.organization, project=project, title=data["title"],
                description=data.get("description", ""), priority=data.get("priority") or Task.Priority.NORMAL,
                due_date=data.get("due_date"), estimate_minutes=data.get("estimate_minutes"),
                assignee=_resolve_task_assignee(membership, project, data.get("assignee_id")),
                position=_next_position(project, status), created_by=membership.user)
    done = _apply_status(membership, task, status)
    task.full_clean()
    task.save()
    _notify_assignee(membership, task)
    publish("task.created", {"task_id": str(task.id), "project_id": str(project.id),
                             "assignee_id": str(task.assignee_id) if task.assignee_id else None},
            organization_id=project.organization_id)
    if done:
        _after_completion(membership, task)
    return task


@transaction.atomic
def update_task(membership, task: Task, data: dict) -> Task:
    _assert_project_open(task.project)
    data = dict(data)
    previous_assignee = task.assignee_id
    if "assignee_id" in data:
        new_id = data.pop("assignee_id")
        # Retirer la tâche à un collègue relève aussi de l'attribution.
        if previous_assignee and previous_assignee != membership.user.id and not has_perm(membership, MANAGE) \
                and str(new_id) != str(previous_assignee):
            raise ForbiddenError("Seul un responsable peut réattribuer la tâche d'un collègue.",
                                 code="assign_forbidden")
        task.assignee = _resolve_task_assignee(membership, task.project, new_id)
    done = False
    if "status" in data:
        status = data.pop("status")
        if status != task.status:
            task.position = _next_position(task.project, status)
        done = _apply_status(membership, task, status)
    for field, value in data.items():
        setattr(task, field, value)
    task.full_clean()
    task.save()
    if task.assignee_id != previous_assignee:
        _notify_assignee(membership, task)
    if done:
        _after_completion(membership, task)
    return task


@transaction.atomic
def move_task(membership, task: Task, status: str, position: int) -> Task:
    """Déplacement sur le tableau : nouvelle colonne et rang (les autres cartes sont renumérotées)."""
    _assert_project_open(task.project)
    done = _apply_status(membership, task, status)
    column = list(task.project.tasks.select_for_update(of=("self",)).filter(status=status)
                  .exclude(id=task.id).order_by("position", "created_at"))
    column.insert(max(0, min(position, len(column))), task)
    for index, item in enumerate(column):
        item.position = index
    task.save()
    Task.objects.bulk_update([t for t in column if t.id != task.id], ["position"])
    if done:
        _after_completion(membership, task)
    return task


@transaction.atomic
def delete_task(membership, task: Task, request=None) -> None:
    if task.time_entries.exists():
        raise ConflictError("Des temps sont rattachés à cette tâche : terminez-la plutôt.", code="task_has_time")
    record("screentimefx.task_deleted", actor=membership.user, organization=task.project.organization,
           resource_type="task", resource_id=task.id,
           metadata={"title": task.title, "project_id": str(task.project_id)}, request=request)
    task.delete()


@transaction.atomic
def add_comment(membership, task: Task, body: str) -> TaskComment:
    _assert_project_open(task.project)
    comment = TaskComment.objects.create(organization_id=task.organization_id, task=task, author=membership.user,
                                         body=body)
    for user_id in {task.assignee_id, task.created_by_id} - {None, membership.user.id}:
        member = task.assignee if user_id == task.assignee_id else task.created_by
        notify(member, "Nouveau commentaire", f"{task.title} : {body[:120]}", organization=task.project.organization,
               link=TASK_LINK.format(id=task.id))
    return comment


# --------------------------------------------------------------------------- #
# Temps
# --------------------------------------------------------------------------- #
def visible_time_entries(membership):
    qs = TimeEntry.objects.filter(organization=membership.organization).select_related("user", "project", "task")
    if not has_perm(membership, VIEW_ALL):
        qs = qs.filter(user=membership.user)
    return qs


def get_own_time_entry(membership, entry_id) -> TimeEntry:
    """Un temps ne se modifie que par son auteur : un responsable reçoit 403, les autres 404."""
    entry = visible_time_entries(membership).filter(id=entry_id).first()
    if entry is None:
        raise NotFoundError("Temps introuvable.", code="time_entry_not_found")
    if entry.user_id != membership.user.id:
        raise ForbiddenError("Seul l'auteur d'un temps peut le modifier ou le supprimer.",
                             code="time_entry_not_owner")
    return entry


def _assert_time_open(organization, settings_obj: ScreenTimeSettings, day: date_type) -> None:
    today = today_for(organization)
    if day > today:
        raise DomainError("Impossible de déclarer du temps dans le futur.", code="invalid_dates")
    if settings_obj.time_lock_days and day < today - timedelta(days=settings_obj.time_lock_days):
        raise ConflictError(f"Les temps de plus de {settings_obj.time_lock_days} jours sont verrouillés.",
                            code="time_locked", details={"time_lock_days": settings_obj.time_lock_days})


def _day_total(organization, user, day: date_type, *, exclude_id=None) -> int:
    qs = TimeEntry.objects.filter(organization=organization, user=user, date=day)
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.aggregate(total=Sum("minutes"))["total"] or 0


def _assert_daily_limit(organization, user, day, minutes: int, *, exclude_id=None) -> None:
    total = _day_total(organization, user, day, exclude_id=exclude_id)
    if total + minutes > MAX_DAY_MINUTES:
        raise DomainError("Plus de 24 h déclarées sur cette journée.", code="daily_limit_exceeded",
                          details={"already": total, "remaining": max(0, MAX_DAY_MINUTES - total)})


def _resolve_target(membership, project_id, task_id):
    project = get_project(membership, project_id)
    _assert_project_open(project)
    task = None
    if task_id:
        task = get_task(membership, task_id)
        if task.project_id != project.id:
            raise DomainError("La tâche n'appartient pas à ce projet.", code="task_project_mismatch")
    return project, task


@transaction.atomic
def create_time_entry(membership, data: dict, request=None) -> TimeEntry:
    org = membership.organization
    settings_obj = get_settings(org, lock=True)  # sérialise les contrôles de plafond journalier
    project, task = _resolve_target(membership, data["project_id"], data.get("task_id"))
    _assert_time_open(org, settings_obj, data["date"])
    _assert_daily_limit(org, membership.user, data["date"], data["minutes"])
    entry = TimeEntry.objects.create(organization=org, user=membership.user, project=project, task=task,
                                     date=data["date"], minutes=data["minutes"], note=data.get("note", ""))
    _publish_logged(entry)
    return entry


@transaction.atomic
def update_time_entry(membership, entry: TimeEntry, data: dict) -> TimeEntry:
    org = membership.organization
    settings_obj = get_settings(org, lock=True)
    if entry.is_running:
        raise ConflictError("Arrêtez d'abord le minuteur.", code="timer_running")
    _assert_time_open(org, settings_obj, entry.date)
    if "project_id" in data or "task_id" in data:
        entry.project, entry.task = _resolve_target(membership, data.get("project_id", entry.project_id),
                                                    data.get("task_id", entry.task_id))
    entry.date = data.get("date", entry.date)
    entry.minutes = data.get("minutes", entry.minutes)
    entry.note = data.get("note", entry.note)
    _assert_time_open(org, settings_obj, entry.date)
    _assert_daily_limit(org, membership.user, entry.date, entry.minutes, exclude_id=entry.id)
    entry.save()
    return entry


@transaction.atomic
def delete_time_entry(membership, entry: TimeEntry, request=None) -> None:
    if not entry.is_running:
        _assert_time_open(membership.organization, get_settings(membership.organization, lock=True), entry.date)
        record("screentimefx.time_deleted", actor=membership.user, organization=membership.organization,
               resource_type="time_entry", resource_id=entry.id,
               metadata={"date": str(entry.date), "minutes": entry.minutes, "project_id": str(entry.project_id)},
               request=request)
    entry.delete()


def running_timer(membership) -> TimeEntry | None:
    return (TimeEntry.objects.select_related("project", "task")
            .filter(organization=membership.organization, user=membership.user, started_at__isnull=False,
                    ended_at__isnull=True).first())


@transaction.atomic
def start_timer(membership, data: dict) -> TimeEntry:
    org = membership.organization
    get_settings(org, lock=True)
    if running_timer(membership):
        raise ConflictError("Un minuteur est déjà en cours.", code="timer_running")
    project, task = _resolve_target(membership, data["project_id"], data.get("task_id"))
    now = timezone.now()
    try:
        with transaction.atomic():
            return TimeEntry.objects.create(organization=org, user=membership.user, project=project, task=task,
                                            date=_local_date(org, now), minutes=0, note=data.get("note", ""),
                                            source=TimeEntry.Source.TIMER, started_at=now)
    except IntegrityError as exc:  # course entre deux onglets : la contrainte en base tranche
        raise ConflictError("Un minuteur est déjà en cours.", code="timer_running") from exc


def stop_timer(membership) -> TimeEntry:
    """
    Arrête le minuteur : durée arrondie à la minute (1 min minimum), imputée au jour de démarrage,
    plafonnée au temps restant sur cette journée (24 h au total).
    Un minuteur qui ne peut plus être imputé (journée pleine, période verrouillée) est abandonné :
    sa suppression est validée AVANT de signaler l'erreur.
    """
    entry, error = _stop_timer(membership)
    if error is not None:
        raise error
    return entry


@transaction.atomic
def _stop_timer(membership):
    org = membership.organization
    settings_obj = get_settings(org, lock=True)
    entry = running_timer(membership)
    if entry is None:
        return None, NotFoundError("Aucun minuteur en cours.", code="timer_not_running")
    now = timezone.now()
    try:
        _assert_time_open(org, settings_obj, entry.date)
    except ConflictError as exc:
        entry.delete()
        return None, exc
    elapsed = max(1, round((now - entry.started_at).total_seconds() / 60))
    remaining = MAX_DAY_MINUTES - _day_total(org, membership.user, entry.date, exclude_id=entry.id)
    if remaining <= 0:
        entry.delete()
        return None, DomainError("Plus de 24 h déclarées sur cette journée.", code="daily_limit_exceeded",
                                 details={"already": MAX_DAY_MINUTES, "remaining": 0})
    entry.ended_at = now
    entry.minutes = min(elapsed, remaining)
    entry.save(update_fields=["ended_at", "minutes", "updated_at"])
    _publish_logged(entry)
    return entry, None


def _publish_logged(entry: TimeEntry) -> None:
    publish("time.logged", {"time_entry_id": str(entry.id), "user_id": str(entry.user_id),
                            "project_id": str(entry.project_id), "task_id": str(entry.task_id) if entry.task_id
                            else None, "date": str(entry.date), "minutes": entry.minutes},
            organization_id=entry.organization_id)
