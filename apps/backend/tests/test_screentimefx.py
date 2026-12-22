"""ScreenTimeFX : projets, visibilité, attribution, tableau Kanban, temps déclarés (auteur seul,
verrouillage, plafond journalier, minuteur), rapports, export CSV, départ d'un membre, isolation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.events.models import OutboxEvent
from apps.events.publisher import process_pending
from apps.notifications.models import Notification
from apps.organizations.models import Membership, Organization
from apps.screentimefx.models import ProjectMember, Task, TimeEntry
from apps.screentimefx.services import today_for


def url(org_id, path=""):
    return f"/api/v1/organizations/{org_id}/screentimefx/{path}"


@pytest.fixture
def workspace(actor, create_org, add_member):
    """Organisation « Suite » avec ScreenTimeFX actif, un manager et deux employés.
    Renvoie un dict : owner, manager, emp, emp2, org_id, today."""

    def _make(email="owner@team.test", name="Team SARL"):
        owner = actor(email)
        org_id = create_org(owner, name)
        assert owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "suite"},
                          format="json").status_code == 200
        assert owner.post(f"/api/v1/organizations/{org_id}/modules/screentimefx/activate/").status_code == 200
        process_pending()
        prefix = email.split("@")[1]
        people = {"owner": owner, "org_id": org_id, "today": today_for(Organization.objects.get(id=org_id))}
        for key, role in (("manager", "manager"), ("emp", "employee"), ("emp2", "employee")):
            people[key] = actor(f"{key}@{prefix}")
            add_member(org_id, people[key], role)
        return people

    return _make


@pytest.fixture
def ws(workspace):
    return workspace()


def _project(client, org_id, name="Site web", member_ids=()):
    r = client.post(url(org_id, "projects/"), {"name": name, "member_ids": [str(m) for m in member_ids]},
                    format="json")
    assert r.status_code == 201, r.content
    return r.json()


def _task(client, org_id, project_id, **data):
    r = client.post(url(org_id, f"projects/{project_id}/tasks/"), {"title": "Maquette", **data}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def _time(client, org_id, project_id, *, minutes=60, date=None, task_id=None, note="", expect=201):
    payload = {"project_id": project_id, "date": str(date), "minutes": minutes, "note": note}
    if task_id:
        payload["task_id"] = task_id
    r = client.post(url(org_id, "time-entries/"), payload, format="json")
    assert r.status_code == expect, r.content
    return r.json()


def _code(response):
    return response.json()["error"]["code"]


# ------------------------------------------------------------------ Accès et rôles
def test_module_required(actor, create_org):
    owner = actor("solo@team.test")
    org_id = create_org(owner)
    r = owner.get(url(org_id, "dashboard/"))
    assert r.status_code == 403 and _code(r) == "module_inactive"


def test_role_matrix(ws):
    org_id, emp, manager = ws["org_id"], ws["emp"], ws["manager"]
    assert emp.get(url(org_id, "dashboard/")).status_code == 200
    assert emp.post(url(org_id, "projects/"), {"name": "Interdit"}, format="json").status_code == 403
    assert emp.get(url(org_id, "exports/time.csv")).status_code == 403
    assert emp.patch(url(org_id, "settings/"), {"time_lock_days": 0}, format="json").status_code == 403
    project = _project(manager, org_id, member_ids=[emp.user.id])
    assert emp.post(url(org_id, f"projects/{project['id']}/tasks/"), {"title": "Ma tâche"},
                    format="json").status_code == 201
    assert manager.get(url(org_id, "exports/time.csv")).status_code == 200


def test_project_visibility(ws):
    org_id, manager, emp, emp2 = ws["org_id"], ws["manager"], ws["emp"], ws["emp2"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    task = _task(manager, org_id, project["id"])
    for path in (f"projects/{project['id']}/", f"projects/{project['id']}/board/", f"tasks/{task['id']}/"):
        assert emp.get(url(org_id, path)).status_code == 200
        assert emp2.get(url(org_id, path)).status_code == 404  # non membre : inexistant
    assert emp2.get(url(org_id, "projects/")).json()["results"] == []
    assert emp2.get(url(org_id, "tasks/")).json()["results"] == []
    _time(emp2, org_id, project["id"], date=ws["today"], expect=404)
    assert manager.post(url(org_id, f"projects/{project['id']}/members/"), {"user_id": str(emp2.user.id)},
                        format="json").status_code == 201
    assert emp2.get(url(org_id, f"tasks/{task['id']}/")).status_code == 200


def test_other_organization_isolation(ws, workspace):
    other = workspace("owner@other.test", "Other SARL")
    project = _project(ws["manager"], ws["org_id"])
    # Un membre d'une autre organisation n'accède à rien, même avec un identifiant valide
    assert other["owner"].get(url(ws["org_id"], f"projects/{project['id']}/")).status_code == 404
    assert other["owner"].get(url(other["org_id"], f"projects/{project['id']}/")).status_code == 404
    _time(other["owner"], other["org_id"], project["id"], date=other["today"], expect=404)
    # On ne peut pas ajouter à un projet quelqu'un d'extérieur à l'organisation
    r = ws["manager"].post(url(ws["org_id"], f"projects/{project['id']}/members/"),
                           {"user_id": str(other["emp"].user.id)}, format="json")
    assert r.status_code == 400 and _code(r) == "assignee_invalid"
    r = ws["manager"].post(url(ws["org_id"], f"projects/{project['id']}/tasks/"),
                           {"title": "Externe", "assignee_id": str(other["emp"].user.id)}, format="json")
    assert r.status_code == 400 and _code(r) == "assignee_invalid", r.json()


def test_server_fields_cannot_be_injected(ws):
    org_id, manager = ws["org_id"], ws["manager"]
    project = _project(manager, org_id)
    for extra in ({"completed_at": "2020-01-01T00:00:00Z"}, {"organization": "x"}, {"created_by": "x"},
                  {"position": 0}):
        r = manager.post(url(org_id, f"projects/{project['id']}/tasks/"), {"title": "T", **extra}, format="json")
        assert r.status_code == 400, extra
    r = manager.post(url(org_id, "time-entries/"), {"project_id": project["id"], "date": str(ws["today"]),
                                                    "minutes": 30, "user_id": str(ws["emp"].user.id)},
                     format="json")
    assert r.status_code == 400  # impossible de déclarer du temps au nom d'un autre


# ------------------------------------------------------------------ Tâches
def test_assignment_rules(ws):
    org_id, manager, emp, emp2 = ws["org_id"], ws["manager"], ws["emp"], ws["emp2"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    mine = _task(emp, org_id, project["id"], assignee_id=str(emp.user.id))
    assert mine["assignee"]["id"] == str(emp.user.id)
    r = emp.post(url(org_id, f"projects/{project['id']}/tasks/"),
                 {"title": "Pour un collègue", "assignee_id": str(emp2.user.id)}, format="json")
    assert r.status_code == 403 and _code(r) == "assign_forbidden"
    # Le manager attribue à un collaborateur hors projet : il est ajouté au projet et notifié
    task = _task(manager, org_id, project["id"], assignee_id=str(emp2.user.id))
    assert ProjectMember.objects.filter(project_id=project["id"], user=emp2.user).exists()
    assert Notification.objects.filter(user=emp2.user, title="Tâche attribuée").exists()
    # Un employé ne retire pas la tâche d'un collègue
    r = emp.patch(url(org_id, f"tasks/{task['id']}/"), {"assignee_id": None}, format="json")
    assert r.status_code == 403
    assert emp.patch(url(org_id, f"tasks/{task['id']}/"), {"status": "in_progress"}, format="json").status_code == 200


def test_completion_and_board_moves(ws):
    org_id, manager, emp = ws["org_id"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    a, b, c = (_task(manager, org_id, project["id"], title=t) for t in ("Tâche A", "Tâche B", "Tâche C"))
    r = emp.post(url(org_id, f"tasks/{c['id']}/move/"), {"status": "todo", "position": 0}, format="json")
    assert r.status_code == 200
    board = emp.get(url(org_id, f"projects/{project['id']}/board/")).json()
    assert [t["title"] for t in board["columns"]["todo"]] == ["Tâche C", "Tâche A", "Tâche B"]
    r = emp.post(url(org_id, f"tasks/{a['id']}/move/"), {"status": "done", "position": 0}, format="json")
    assert r.json()["completed_at"] and r.json()["completed_by"]["id"] == str(emp.user.id)
    assert OutboxEvent.objects.filter(event_type="task.completed", payload__task_id=a["id"]).exists()
    assert Notification.objects.filter(user=manager.user, title="Tâche terminée").exists()
    r = emp.patch(url(org_id, f"tasks/{a['id']}/"), {"status": "review"}, format="json")
    assert r.json()["completed_at"] is None
    assert b["status"] == "todo"


def test_archived_project_is_read_only(ws):
    org_id, manager = ws["org_id"], ws["manager"]
    project = _project(manager, org_id)
    task = _task(manager, org_id, project["id"])
    assert manager.patch(url(org_id, f"projects/{project['id']}/"), {"status": "archived"},
                         format="json").status_code == 200
    for r in (manager.patch(url(org_id, f"tasks/{task['id']}/"), {"title": "Nouveau"}, format="json"),
              manager.post(url(org_id, f"projects/{project['id']}/tasks/"), {"title": "Nouveau"}, format="json"),
              manager.post(url(org_id, f"tasks/{task['id']}/comments/"), {"body": "?"}, format="json")):
        assert r.status_code == 409 and _code(r) == "project_archived"
    _time(manager, org_id, project["id"], date=ws["today"], expect=409)
    assert AuditLog.objects.filter(action="screentimefx.project_archived").exists()


def test_deletion_rules(ws):
    org_id, manager, emp = ws["org_id"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    task = _task(manager, org_id, project["id"])
    assert emp.delete(url(org_id, f"tasks/{task['id']}/")).status_code == 403
    _time(emp, org_id, project["id"], task_id=task["id"], date=ws["today"])
    r = manager.delete(url(org_id, f"tasks/{task['id']}/"))
    assert r.status_code == 409 and _code(r) == "task_has_time"
    r = manager.delete(url(org_id, f"projects/{project['id']}/"))
    assert r.status_code == 409 and _code(r) == "project_has_time"
    empty = _project(manager, org_id, name="Vide")
    other_task = _task(manager, org_id, empty["id"])
    assert manager.delete(url(org_id, f"tasks/{other_task['id']}/")).status_code == 204
    assert manager.delete(url(org_id, f"projects/{empty['id']}/")).status_code == 204
    assert AuditLog.objects.filter(action="screentimefx.task_deleted").exists()
    assert AuditLog.objects.filter(action="screentimefx.project_deleted").exists()


def test_project_member_removal(ws):
    org_id, manager, emp = ws["org_id"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    task = _task(manager, org_id, project["id"], assignee_id=str(emp.user.id))
    r = manager.delete(url(org_id, f"projects/{project['id']}/members/{manager.user.id}/"))
    assert r.status_code == 409 and _code(r) == "member_is_owner"
    assert manager.delete(url(org_id, f"projects/{project['id']}/members/{emp.user.id}/")).status_code == 204
    assert Task.objects.get(id=task["id"]).assignee_id is None
    assert emp.get(url(org_id, f"projects/{project['id']}/")).status_code == 404


# ------------------------------------------------------------------ Temps
def test_time_entry_rules(ws):
    org_id, manager, emp, today = ws["org_id"], ws["manager"], ws["emp"], ws["today"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    other = _project(manager, org_id, name="Autre", member_ids=[emp.user.id])
    other_task = _task(manager, org_id, other["id"])
    r = emp.post(url(org_id, "time-entries/"), {"project_id": project["id"], "date": str(today + timedelta(days=1)),
                                                "minutes": 30}, format="json")
    assert r.status_code == 400 and _code(r) == "invalid_dates"
    r = emp.post(url(org_id, "time-entries/"), {"project_id": project["id"], "date": str(today - timedelta(days=15)),
                                                "minutes": 30}, format="json")
    assert r.status_code == 409 and _code(r) == "time_locked"
    r = emp.post(url(org_id, "time-entries/"), {"project_id": project["id"], "task_id": other_task["id"],
                                                "date": str(today), "minutes": 30}, format="json")
    assert r.status_code == 400 and _code(r) == "task_project_mismatch"
    for minutes in (0, 1441):
        r = emp.post(url(org_id, "time-entries/"), {"project_id": project["id"], "date": str(today),
                                                    "minutes": minutes}, format="json")
        assert r.status_code == 400
    _time(emp, org_id, project["id"], minutes=1400, date=today)
    r = emp.post(url(org_id, "time-entries/"), {"project_id": project["id"], "date": str(today), "minutes": 41},
                 format="json")
    assert r.status_code == 400 and _code(r) == "daily_limit_exceeded"
    assert r.json()["error"]["details"]["remaining"] == 40
    _time(emp, org_id, project["id"], minutes=40, date=today)


def test_time_is_only_editable_by_its_author(ws):
    org_id, manager, emp, emp2 = ws["org_id"], ws["manager"], ws["emp"], ws["emp2"]
    project = _project(manager, org_id, member_ids=[emp.user.id, emp2.user.id])
    entry = _time(emp, org_id, project["id"], date=ws["today"])
    r = manager.patch(url(org_id, f"time-entries/{entry['id']}/"), {"minutes": 1}, format="json")
    assert r.status_code == 403 and _code(r) == "time_entry_not_owner"
    assert manager.delete(url(org_id, f"time-entries/{entry['id']}/")).status_code == 403
    assert emp2.patch(url(org_id, f"time-entries/{entry['id']}/"), {"minutes": 1}, format="json").status_code == 404
    assert emp2.get(url(org_id, "time-entries/")).json()["results"] == []
    assert len(manager.get(url(org_id, "time-entries/")).json()["results"]) == 1
    r = emp.patch(url(org_id, f"time-entries/{entry['id']}/"), {"minutes": 90}, format="json")
    assert r.json()["minutes"] == 90
    assert emp.delete(url(org_id, f"time-entries/{entry['id']}/")).status_code == 204
    assert AuditLog.objects.filter(action="screentimefx.time_deleted", actor=emp.user).exists()


def test_old_time_cannot_be_edited(ws):
    org_id, manager, emp, today = ws["org_id"], ws["manager"], ws["emp"], ws["today"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    entry = _time(emp, org_id, project["id"], date=today - timedelta(days=10))
    assert manager.patch(url(org_id, "settings/"), {"time_lock_days": 7}, format="json").status_code == 200
    r = emp.patch(url(org_id, f"time-entries/{entry['id']}/"), {"minutes": 5}, format="json")
    assert r.status_code == 409 and _code(r) == "time_locked"
    assert emp.delete(url(org_id, f"time-entries/{entry['id']}/")).status_code == 409
    assert AuditLog.objects.filter(action="screentimefx.settings_updated").exists()


def test_timer(ws):
    org_id, manager, emp = ws["org_id"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    task = _task(manager, org_id, project["id"])
    r = emp.post(url(org_id, "timer/start/"), {"project_id": project["id"], "task_id": task["id"]}, format="json")
    assert r.status_code == 201 and r.json()["is_running"]
    r = emp.post(url(org_id, "timer/start/"), {"project_id": project["id"]}, format="json")
    assert r.status_code == 409 and _code(r) == "timer_running"
    assert emp.get(url(org_id, "timer/")).json()["id"]
    # Un minuteur en cours ne compte pas dans les totaux et ne se modifie pas
    assert emp.get(url(org_id, "dashboard/")).json()["me"]["minutes_today"] == 0
    running = TimeEntry.objects.get(user=emp.user)
    assert emp.patch(url(org_id, f"time-entries/{running.id}/"), {"minutes": 5}, format="json").status_code == 409
    TimeEntry.objects.filter(id=running.id).update(started_at=timezone.now() - timedelta(minutes=45))
    r = emp.post(url(org_id, "timer/stop/"))
    assert r.status_code == 200 and r.json()["minutes"] == 45 and not r.json()["is_running"]
    assert OutboxEvent.objects.filter(event_type="time.logged", payload__minutes=45).exists()
    r = emp.post(url(org_id, "timer/stop/"))
    assert r.status_code == 404 and _code(r) == "timer_not_running"


def test_timer_is_capped_by_the_daily_limit(ws):
    org_id, manager, emp, today = ws["org_id"], ws["manager"], ws["emp"], ws["today"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    _time(emp, org_id, project["id"], minutes=1430, date=today)
    entry = emp.post(url(org_id, "timer/start/"), {"project_id": project["id"]}, format="json").json()
    TimeEntry.objects.filter(id=entry["id"]).update(started_at=timezone.now() - timedelta(hours=2))
    assert emp.post(url(org_id, "timer/stop/")).json()["minutes"] == 10


@pytest.mark.django_db(transaction=True)  # vraie validation de transaction, comme en production
def test_forgotten_timer_in_locked_period_is_discarded(ws):
    org_id, manager, emp, today = ws["org_id"], ws["manager"], ws["emp"], ws["today"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    entry = emp.post(url(org_id, "timer/start/"), {"project_id": project["id"]}, format="json").json()
    TimeEntry.objects.filter(id=entry["id"]).update(started_at=timezone.now() - timedelta(days=30),
                                                    date=today - timedelta(days=30))
    r = emp.post(url(org_id, "timer/stop/"))
    assert r.status_code == 409 and _code(r) == "time_locked"
    assert not TimeEntry.objects.filter(id=entry["id"]).exists()  # abandon bien enregistré
    assert emp.post(url(org_id, "timer/start/"), {"project_id": project["id"]}, format="json").status_code == 201


# ------------------------------------------------------------------ Rapports et export
def test_timesheet_and_reports_scope(ws):
    org_id, manager, emp, emp2, today = ws["org_id"], ws["manager"], ws["emp"], ws["emp2"], ws["today"]
    project = _project(manager, org_id, member_ids=[emp.user.id, emp2.user.id])
    task = _task(manager, org_id, project["id"], estimate_minutes=120)
    _time(emp, org_id, project["id"], task_id=task["id"], minutes=90, date=today)
    _time(emp2, org_id, project["id"], minutes=30, date=today)
    sheet = emp.get(url(org_id, "timesheet/")).json()
    assert sheet["total"] == 90 and sheet["rows"][0]["task"]["title"] == "Maquette"
    assert emp2.get(url(org_id, f"timesheet/?user={emp.user.id}")).status_code == 404
    assert manager.get(url(org_id, f"timesheet/?user={emp.user.id}")).json()["total"] == 90
    mine = emp.get(url(org_id, "reports/time/?group_by=member")).json()
    assert mine["scope"] == "me" and mine["total_minutes"] == 90 and len(mine["rows"]) == 1
    team = manager.get(url(org_id, "reports/time/?group_by=member")).json()
    assert team["scope"] == "team" and team["total_minutes"] == 120
    by_task = manager.get(url(org_id, "reports/time/?group_by=task")).json()
    assert {r["label"]: r["estimate_minutes"] for r in by_task["rows"]}["Maquette"] == 120
    assert manager.get(url(org_id, "reports/time/?group_by=hack")).status_code == 400
    assert manager.get(url(org_id, "reports/time/?user=pas-un-uuid")).status_code == 400


def test_dashboard_team_section_requires_view_all(ws):
    org_id, manager, emp = ws["org_id"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    _task(manager, org_id, project["id"], assignee_id=str(emp.user.id),
          due_date=str(ws["today"] - timedelta(days=1)))
    assert emp.get(url(org_id, "dashboard/")).json()["team"] is None
    assert emp.get(url(org_id, "dashboard/")).json()["me"]["overdue"] == 1
    team = manager.get(url(org_id, "dashboard/")).json()["team"]
    assert team["overdue"] == 1
    assert {m["user"]["id"]: m["open_tasks"] for m in team["members"]}[str(emp.user.id)] == 1


def test_csv_export_is_safe_scoped_and_audited(ws):
    org_id, manager, emp = ws["org_id"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, name="=cmd|' /C calc'!A0", member_ids=[emp.user.id])
    _time(emp, org_id, project["id"], date=ws["today"], note="@SUM(1+1)")
    r = manager.get(url(org_id, "exports/time.csv"))
    assert r.status_code == 200 and r["Content-Type"].startswith("text/csv")
    body = r.content.decode("utf-8-sig")
    assert "'=cmd" in body and "'@SUM" in body and "1,00" in body
    assert AuditLog.objects.filter(action="screentimefx.exported", actor=manager.user).exists()


# ------------------------------------------------------------------ Interconnexion
def test_member_leaving_organization_frees_tasks_and_keeps_time(ws):
    org_id, owner, manager, emp = ws["org_id"], ws["owner"], ws["manager"], ws["emp"]
    project = _project(manager, org_id, member_ids=[emp.user.id])
    task = _task(manager, org_id, project["id"], assignee_id=str(emp.user.id))
    _time(emp, org_id, project["id"], date=ws["today"])
    emp.post(url(org_id, "timer/start/"), {"project_id": project["id"]}, format="json")
    membership = Membership.objects.get(organization_id=org_id, user=emp.user)
    assert owner.delete(f"/api/v1/organizations/{org_id}/members/{membership.id}/").status_code == 204
    process_pending()
    assert Task.objects.get(id=task["id"]).assignee_id is None
    assert not ProjectMember.objects.filter(project_id=project["id"], user=emp.user).exists()
    assert TimeEntry.objects.filter(user=emp.user, ended_at__isnull=True, started_at__isnull=False).count() == 0
    assert TimeEntry.objects.filter(user=emp.user).count() == 1  # historique conservé


def test_web_forms_payloads(ws):
    """Charges utiles exactement comme les formulaires React les envoient."""
    org_id, manager, emp, today = ws["org_id"], ws["manager"], ws["emp"], ws["today"]
    r = manager.post(url(org_id, "projects/"), {"name": "Refonte", "description": "", "color": "#0ea5e9",
                                                "member_ids": [str(emp.user.id)]}, format="json")
    assert r.status_code == 201, r.json()
    project_id = r.json()["id"]
    r = manager.post(url(org_id, f"projects/{project_id}/tasks/"), {
        "title": "Maquettes", "description": "", "priority": "high", "status": "todo",
        "assignee_id": str(emp.user.id), "due_date": None, "estimate_minutes": 90}, format="json")
    assert r.status_code == 201, r.json()
    task_id = r.json()["id"]
    r = emp.patch(url(org_id, f"tasks/{task_id}/"), {"title": "Maquettes v2", "description": "Accueil",
                                                     "priority": "urgent", "due_date": str(today),
                                                     "estimate_minutes": None, "assignee_id": str(emp.user.id)},
                  format="json")
    assert r.status_code == 200, r.json()
    r = emp.post(url(org_id, "time-entries/"), {"project_id": project_id, "task_id": task_id, "date": str(today),
                                                "minutes": 75, "note": ""}, format="json")
    assert r.status_code == 201, r.json()
    r = emp.post(url(org_id, "timer/start/"), {"project_id": project_id, "task_id": None, "note": ""}, format="json")
    assert r.status_code == 201, r.json()
    r = manager.patch(url(org_id, "settings/"), {"workday_minutes": 450, "time_lock_days": 30}, format="json")
    assert r.status_code == 200, r.json()
