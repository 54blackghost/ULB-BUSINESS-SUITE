"""
Indicateurs ScreenTimeFX : tableau de bord, feuille de temps hebdomadaire, rapport de temps, export CSV.

Toutes les fonctions partent des querysets « visibles » des services : un collaborateur sans
`screentimefx.view_all` ne voit jamais que ses propres temps et les projets dont il est membre.
Les minuteurs en cours (minutes = 0, non terminés) sont exclus des totaux.
"""

from __future__ import annotations

import csv
import io
from datetime import timedelta

from django.db.models import Count, Q, Sum

from apps.access.permissions import has_perm
from apps.organizations.services import members_with_permission
from common.exceptions import NotFoundError
from common.spreadsheet import safe_cell

from .models import Project, Task, TimeEntry
from .services import VIEW_ALL, get_settings, today_for, visible_tasks, visible_time_entries

REPORT_GROUPS = ("member", "project", "task")


def week_start(day):
    return day - timedelta(days=day.weekday())


def _user(user) -> dict | None:
    if user is None:
        return None
    return {"id": str(user.id), "full_name": user.full_name or user.email}


def _finished(qs):
    return qs.exclude(started_at__isnull=False, ended_at__isnull=True)


def _minutes(qs) -> int:
    return _finished(qs).aggregate(total=Sum("minutes"))["total"] or 0


def dashboard(membership) -> dict:
    org = membership.organization
    today = today_for(org)
    monday = week_start(today)
    sunday = monday + timedelta(days=6)
    settings_obj = get_settings(org)
    open_tasks = visible_tasks(membership).filter(project__status=Project.Status.ACTIVE).exclude(
        status=Task.Status.DONE)
    mine = open_tasks.filter(assignee=membership.user)
    own_time = TimeEntry.objects.filter(organization=org, user=membership.user)
    data = {
        "today": str(today),
        "week_start": str(monday),
        "workday_minutes": settings_obj.workday_minutes,
        "me": {
            "open_tasks": mine.count(),
            "overdue": mine.filter(due_date__lt=today).count(),
            "due_this_week": mine.filter(due_date__gte=today, due_date__lte=sunday).count(),
            "minutes_today": _minutes(own_time.filter(date=today)),
            "minutes_week": _minutes(own_time.filter(date__gte=monday, date__lte=sunday)),
        },
        "team": None,
    }
    if has_perm(membership, VIEW_ALL):
        week_time = _finished(TimeEntry.objects.filter(organization=org, date__gte=monday, date__lte=sunday))
        per_user = {str(r["user_id"]): r["total"] for r in week_time.values("user_id").annotate(total=Sum("minutes"))}
        tasks_per_user = {str(r["assignee_id"]): r for r in open_tasks.filter(assignee__isnull=False)
                          .values("assignee_id").annotate(open=Count("id"),
                                                          overdue=Count("id", filter=Q(due_date__lt=today)))}
        members = []
        for user in members_with_permission(org, "screentimefx.view"):
            counts = tasks_per_user.get(str(user.id), {})
            members.append({"user": _user(user), "minutes_week": per_user.get(str(user.id), 0),
                            "open_tasks": counts.get("open", 0), "overdue": counts.get("overdue", 0)})
        by_status = dict(visible_tasks(membership).filter(project__status=Project.Status.ACTIVE)
                         .values_list("status").annotate(n=Count("id")))
        projects = [
            {"id": str(r["project_id"]), "name": r["project__name"], "color": r["project__color"],
             "minutes": r["total"]}
            for r in week_time.values("project_id", "project__name", "project__color")
            .annotate(total=Sum("minutes")).order_by("-total")[:10]
        ]
        data["team"] = {
            "tasks_by_status": {status: by_status.get(status, 0) for status in Task.Status.values},
            "overdue": open_tasks.filter(due_date__lt=today).count(),
            "unassigned": open_tasks.filter(assignee__isnull=True).count(),
            "minutes_week": sum(per_user.values()),
            "members": sorted(members, key=lambda m: -m["minutes_week"]),
            "projects_week": projects,
        }
    return data


def timesheet(membership, user, monday) -> dict:
    """Feuille de temps d'une personne sur 7 jours, une ligne par projet / tâche."""
    if user.id != membership.user.id and not has_perm(membership, VIEW_ALL):
        raise NotFoundError("Feuille de temps introuvable.", code="timesheet_not_found")
    days = [monday + timedelta(days=i) for i in range(7)]
    entries = (_finished(TimeEntry.objects.filter(organization=membership.organization, user=user,
                                                  date__gte=days[0], date__lte=days[-1]))
               .select_related("project", "task").order_by("project__name", "task__title"))
    rows: dict = {}
    totals = [0] * 7
    for entry in entries:
        key = (entry.project_id, entry.task_id)
        row = rows.setdefault(key, {
            "project": {"id": str(entry.project_id), "name": entry.project.name, "color": entry.project.color},
            "task": {"id": str(entry.task_id), "title": entry.task.title} if entry.task_id else None,
            "days": [0] * 7, "total": 0,
        })
        index = (entry.date - monday).days
        row["days"][index] += entry.minutes
        row["total"] += entry.minutes
        totals[index] += entry.minutes
    settings_obj = get_settings(membership.organization)
    return {"user": _user(user), "week_start": str(monday), "days": [str(d) for d in days],
            "rows": list(rows.values()), "totals": totals, "total": sum(totals),
            "capacity": settings_obj.workday_minutes * 5, "workday_minutes": settings_obj.workday_minutes}


def _report_queryset(membership, date_from, date_to, *, user_id=None, project_id=None):
    qs = _finished(visible_time_entries(membership)).filter(date__gte=date_from, date__lte=date_to)
    if user_id:
        qs = qs.filter(user_id=user_id)
    if project_id:
        qs = qs.filter(project_id=project_id)
    return qs


def time_report(membership, date_from, date_to, *, group_by="member", user_id=None, project_id=None) -> dict:
    qs = _report_queryset(membership, date_from, date_to, user_id=user_id, project_id=project_id)
    if group_by == "project":
        rows = [{"key": str(r["project_id"]), "label": r["project__name"], "color": r["project__color"],
                 "minutes": r["total"], "entries": r["n"]}
                for r in qs.values("project_id", "project__name", "project__color")
                .annotate(total=Sum("minutes"), n=Count("id")).order_by("-total")]
    elif group_by == "task":
        rows = [{"key": str(r["task_id"]) if r["task_id"] else None,
                 "label": r["task__title"] or "(sans tâche)", "project": r["project__name"],
                 "estimate_minutes": r["task__estimate_minutes"], "minutes": r["total"], "entries": r["n"]}
                for r in qs.values("task_id", "task__title", "task__estimate_minutes", "project__name")
                .annotate(total=Sum("minutes"), n=Count("id")).order_by("-total")[:500]]
    else:
        rows = []
        for r in (qs.values("user_id", "user__first_name", "user__last_name", "user__email")
                  .annotate(total=Sum("minutes"), n=Count("id")).order_by("-total")):
            name = f"{r['user__first_name']} {r['user__last_name']}".strip() or r["user__email"]
            rows.append({"key": str(r["user_id"]), "label": name, "minutes": r["total"], "entries": r["n"]})
    return {"date_from": str(date_from), "date_to": str(date_to), "group_by": group_by, "rows": rows,
            "total_minutes": _minutes(qs),
            "scope": "team" if has_perm(membership, VIEW_ALL) else "me"}


CSV_HEADER = ["Date", "Collaborateur", "Projet", "Tache", "Minutes", "Heures", "Note", "Source"]


def export_time_csv(membership, date_from, date_to, *, user_id=None, project_id=None) -> str:
    qs = (_report_queryset(membership, date_from, date_to, user_id=user_id, project_id=project_id)
          .select_related("user", "project", "task").order_by("date", "user__email"))
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(CSV_HEADER)
    for e in qs.iterator():
        hours = f"{e.minutes / 60:.2f}".replace(".", ",")
        writer.writerow([safe_cell(v) for v in (
            e.date.isoformat(), e.user.full_name or e.user.email, e.project.name, e.task.title if e.task else "",
            e.minutes, hours, e.note, e.get_source_display())])
    return buffer.getvalue()
