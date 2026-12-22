"""
API ScreenTimeFX. Toutes les routes exigent le module `screentimefx` utilisable par l'organisation.

Permissions :
- `screentimefx.view`     : consulter ses projets, leurs tâches, ses temps, son tableau de bord ;
- `screentimefx.work`     : créer / faire avancer des tâches, commenter, déclarer son temps ;
- `screentimefx.manage`   : projets, membres, attribution à autrui, suppression de tâches, paramètres ;
- `screentimefx.view_all` : tous les projets et les temps de toute l'équipe (rapports d'équipe) ;
- `screentimefx.export`   : export CSV des temps (dans le périmètre visible).
"""

import uuid
from datetime import date as date_type

from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.http import HttpResponse
from django.utils.decorators import method_decorator
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission
from apps.audit.services import record
from apps.identity.serializers import UserPublicSerializer
from apps.organizations.services import members_with_permission
from common.exceptions import DomainError

from . import reports, services
from .models import Project, Task, TaskComment, TimeEntry
from .serializers import (
    CommentInputSerializer,
    CommentSerializer,
    MemberInputSerializer,
    ProjectCreateSerializer,
    ProjectSerializer,
    ProjectUpdateSerializer,
    ScreenTimeSettingsSerializer,
    ScreenTimeSettingsWriteSerializer,
    TaskCreateSerializer,
    TaskDetailSerializer,
    TaskMoveSerializer,
    TaskSerializer,
    TaskUpdateSerializer,
    TimeEntryCreateSerializer,
    TimeEntrySerializer,
    TimeEntryUpdateSerializer,
    TimerStartSerializer,
)

TAG = ["screentimefx"]
MAX_PERIOD_DAYS = 3660
DONE_ON_BOARD = 50  # cartes « Terminée » affichées sur le tableau (les plus récentes)
PERIOD_PARAMS = [OpenApiParameter("from", str), OpenApiParameter("to", str)]


class STView(APIView):
    permission_classes = [OrganizationPermission]
    required_module = "screentimefx"


class STListView(ListAPIView):
    permission_classes = [OrganizationPermission]
    required_module = "screentimefx"


def _date_param(request, name, default):
    raw = request.query_params.get(name)
    if not raw:
        return default
    try:
        return date_type.fromisoformat(raw)
    except ValueError as exc:
        raise DomainError("Date invalide (AAAA-MM-JJ attendu).", code="invalid_dates") from exc


def _period(request):
    today = services.today_for(request.organization)
    date_from = _date_param(request, "from", today.replace(day=1))
    date_to = _date_param(request, "to", today)
    if date_from > date_to or (date_to - date_from).days > MAX_PERIOD_DAYS:
        raise DomainError("Période invalide (10 ans maximum).", code="invalid_dates")
    return date_from, date_to


def _uuid_param(request, name):
    """Filtre UUID optionnel ; une valeur invalide est refusée plutôt qu'ignorée."""
    raw = request.query_params.get(name)
    if not raw:
        return None
    try:
        return uuid.UUID(raw)
    except ValueError as exc:
        raise DomainError(f"Paramètre « {name} » invalide.", code="invalid_parameter") from exc


def _with_task_stats(qs):
    spent = (TimeEntry.objects.filter(task=OuterRef("pk")).values("task")
             .annotate(total=Sum("minutes")).values("total"))
    comments = (TaskComment.objects.filter(task=OuterRef("pk")).values("task")
                .annotate(n=Count("id")).values("n"))
    return qs.annotate(spent_minutes=Coalesce(Subquery(spent, output_field=IntegerField()), Value(0)),
                       comments_count=Coalesce(Subquery(comments, output_field=IntegerField()), Value(0)))


def _with_project_stats(qs):
    return qs.annotate(open_tasks=Count("tasks", filter=~Q(tasks__status=Task.Status.DONE), distinct=True),
                       done_tasks=Count("tasks", filter=Q(tasks__status=Task.Status.DONE), distinct=True),
                       members_count=Count("memberships", distinct=True))


def _task_detail(membership, task_id, code=status.HTTP_200_OK):
    task = _with_task_stats(services.visible_tasks(membership).select_related("created_by", "completed_by")) \
        .filter(id=task_id).first()
    return Response(TaskDetailSerializer(task).data, status=code)


def _project_detail(membership, project_id, code=status.HTTP_200_OK):
    project = _with_project_stats(services.visible_projects(membership)).get(id=project_id)
    return Response(ProjectSerializer(project).data, status=code)


# ------------------------------------------------------------------ Tableau de bord et paramètres
class DashboardView(STView):
    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id):
        data = reports.dashboard(request.membership)
        timer = services.running_timer(request.membership)
        data["timer"] = TimeEntrySerializer(timer).data if timer else None
        return Response(data)


class SettingsView(STView):
    required_permissions = {"GET": "screentimefx.view", "PATCH": "screentimefx.manage"}

    @extend_schema(responses=ScreenTimeSettingsSerializer, tags=TAG)
    def get(self, request, organization_id):
        return Response(ScreenTimeSettingsSerializer(services.get_settings(request.organization)).data)

    @extend_schema(request=ScreenTimeSettingsWriteSerializer, responses=ScreenTimeSettingsSerializer, tags=TAG)
    def patch(self, request, organization_id):
        s = ScreenTimeSettingsWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(ScreenTimeSettingsSerializer(services.update_settings(request.membership, s.validated_data,
                                                                    request=request)).data)


class MembersView(STView):
    """Collaborateurs ayant accès à ScreenTimeFX (ajout aux projets, attribution)."""

    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(responses=UserPublicSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        users = members_with_permission(request.organization, "screentimefx.view")
        return Response(UserPublicSerializer(users, many=True).data)


# ------------------------------------------------------------------ Projets
class ProjectListCreateView(STListView):
    serializer_class = ProjectSerializer
    required_permissions = {"GET": "screentimefx.view", "POST": "screentimefx.manage"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("status", str), OpenApiParameter("q", str)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        p = self.request.query_params
        qs = _with_project_stats(services.visible_projects(self.request.membership))
        qs = qs.filter(status=p["status"]) if p.get("status") in Project.Status.values else \
            qs.filter(status=Project.Status.ACTIVE)
        q = p.get("q", "").strip()[:100]
        return (qs.filter(name__icontains=q) if q else qs).order_by("name")

    @extend_schema(request=ProjectCreateSerializer, responses={201: ProjectSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = ProjectCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        project = services.create_project(request.membership, s.validated_data, request=request)
        return _project_detail(request.membership, project.id, status.HTTP_201_CREATED)


class ProjectDetailView(STView):
    required_permissions = {"GET": "screentimefx.view", "PATCH": "screentimefx.manage",
                            "DELETE": "screentimefx.manage"}

    @extend_schema(responses=ProjectSerializer, tags=TAG)
    def get(self, request, organization_id, project_id):
        services.get_project(request.membership, project_id)
        return _project_detail(request.membership, project_id)

    @extend_schema(request=ProjectUpdateSerializer, responses=ProjectSerializer, tags=TAG)
    def patch(self, request, organization_id, project_id):
        project = services.get_project(request.membership, project_id)
        s = ProjectUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.update_project(request.membership, project, s.validated_data, request=request)
        return _project_detail(request.membership, project_id)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, project_id):
        services.delete_project(request.membership, services.get_project(request.membership, project_id),
                                request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProjectBoardView(STView):
    """Tableau Kanban : tâches du projet par colonne (les 50 dernières terminées seulement)."""

    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id, project_id):
        project = services.get_project(request.membership, project_id)
        tasks = _with_task_stats(Task.objects.filter(project=project).select_related("project", "assignee"))
        columns = {}
        for value in Task.Status.values:
            column = tasks.filter(status=value)
            if value == Task.Status.DONE:
                column = column.order_by("-completed_at")[:DONE_ON_BOARD]
            columns[value] = TaskSerializer(column, many=True).data
        return Response({"project": ProjectSerializer(_with_project_stats(Project.objects.filter(id=project.id))
                                                      .get()).data, "columns": columns})


class ProjectMembersView(STView):
    required_permissions = {"GET": "screentimefx.view", "POST": "screentimefx.manage"}

    @extend_schema(responses=UserPublicSerializer(many=True), tags=TAG)
    def get(self, request, organization_id, project_id):
        project = services.get_project(request.membership, project_id)
        return Response(UserPublicSerializer(services.project_members(project), many=True).data)

    @extend_schema(request=MemberInputSerializer, responses={201: UserPublicSerializer}, tags=TAG)
    def post(self, request, organization_id, project_id):
        project = services.get_project(request.membership, project_id)
        s = MemberInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = services.add_project_member(request.membership, project, s.validated_data["user_id"], request=request)
        return Response(UserPublicSerializer(user).data, status=status.HTTP_201_CREATED)


class ProjectMemberDetailView(STView):
    required_permissions = {"DELETE": "screentimefx.manage"}

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, project_id, user_id):
        project = services.get_project(request.membership, project_id)
        services.remove_project_member(request.membership, project, user_id, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ Tâches
class TaskListView(STListView):
    serializer_class = TaskSerializer
    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter(p, str) for p in
                                         ("project", "assignee", "status", "priority", "q")]
                   + [OpenApiParameter("open", bool), OpenApiParameter("overdue", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        request = self.request
        p = request.query_params
        qs = _with_task_stats(services.visible_tasks(request.membership))
        project_id = _uuid_param(request, "project")
        if project_id:
            qs = qs.filter(project_id=project_id)
        else:
            qs = qs.filter(project__status=Project.Status.ACTIVE)
        assignee = p.get("assignee")
        if assignee == "me":
            qs = qs.filter(assignee=request.user)
        elif assignee == "unassigned":
            qs = qs.filter(assignee__isnull=True)
        elif assignee:
            qs = qs.filter(assignee_id=_uuid_param(request, "assignee"))
        if p.get("status") in Task.Status.values:
            qs = qs.filter(status=p["status"])
        if p.get("priority") in Task.Priority.values:
            qs = qs.filter(priority=p["priority"])
        if p.get("open") == "true":
            qs = qs.exclude(status=Task.Status.DONE)
        if p.get("overdue") == "true":
            qs = qs.exclude(status=Task.Status.DONE).filter(due_date__lt=services.today_for(request.organization))
        q = p.get("q", "").strip()[:100]
        if q:
            qs = qs.filter(title__icontains=q)
        return qs.order_by("due_date", "-priority", "created_at") if p.get("open") == "true" else qs


class ProjectTaskCreateView(STView):
    required_permissions = {"POST": "screentimefx.work"}

    @extend_schema(request=TaskCreateSerializer, responses={201: TaskDetailSerializer}, tags=TAG)
    def post(self, request, organization_id, project_id):
        project = services.get_project(request.membership, project_id)
        s = TaskCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        task = services.create_task(request.membership, project, s.validated_data)
        return _task_detail(request.membership, task.id, status.HTTP_201_CREATED)


class TaskDetailView(STView):
    required_permissions = {"GET": "screentimefx.view", "PATCH": "screentimefx.work",
                            "DELETE": "screentimefx.manage"}

    @extend_schema(responses=TaskDetailSerializer, tags=TAG)
    def get(self, request, organization_id, task_id):
        services.get_task(request.membership, task_id)
        return _task_detail(request.membership, task_id)

    @extend_schema(request=TaskUpdateSerializer, responses=TaskDetailSerializer, tags=TAG)
    def patch(self, request, organization_id, task_id):
        task = services.get_task(request.membership, task_id)
        s = TaskUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.update_task(request.membership, task, s.validated_data)
        return _task_detail(request.membership, task_id)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, task_id):
        services.delete_task(request.membership, services.get_task(request.membership, task_id), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TaskMoveView(STView):
    required_permissions = {"POST": "screentimefx.work"}

    @extend_schema(request=TaskMoveSerializer, responses=TaskDetailSerializer, tags=TAG)
    def post(self, request, organization_id, task_id):
        task = services.get_task(request.membership, task_id)
        s = TaskMoveSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.move_task(request.membership, task, **s.validated_data)
        return _task_detail(request.membership, task_id)


class TaskCommentsView(STView):
    required_permissions = {"GET": "screentimefx.view", "POST": "screentimefx.work"}

    @extend_schema(responses=CommentSerializer(many=True), tags=TAG)
    def get(self, request, organization_id, task_id):
        task = services.get_task(request.membership, task_id)
        return Response(CommentSerializer(task.comments.select_related("author")[:500], many=True).data)

    @extend_schema(request=CommentInputSerializer, responses={201: CommentSerializer}, tags=TAG)
    def post(self, request, organization_id, task_id):
        task = services.get_task(request.membership, task_id)
        s = CommentInputSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        comment = services.add_comment(request.membership, task, s.validated_data["body"])
        return Response(CommentSerializer(comment).data, status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------ Temps
class TimeEntryListCreateView(STListView):
    serializer_class = TimeEntrySerializer
    required_permissions = {"GET": "screentimefx.view", "POST": "screentimefx.work"}

    @extend_schema(tags=TAG, parameters=PERIOD_PARAMS + [OpenApiParameter(p, str) for p in
                                                         ("user", "project", "task")])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        request = self.request
        qs = services.visible_time_entries(request.membership)
        if request.query_params.get("user") == "me":
            qs = qs.filter(user=request.user)
        elif request.query_params.get("user"):
            qs = qs.filter(user_id=_uuid_param(request, "user"))
        for name in ("project", "task"):
            value = _uuid_param(request, name)
            if value:
                qs = qs.filter(**{f"{name}_id": value})
        if request.query_params.get("from") or request.query_params.get("to"):
            date_from, date_to = _period(request)
            qs = qs.filter(date__gte=date_from, date__lte=date_to)
        return qs

    @extend_schema(request=TimeEntryCreateSerializer, responses={201: TimeEntrySerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = TimeEntryCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        entry = services.create_time_entry(request.membership, s.validated_data, request=request)
        return Response(TimeEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


class TimeEntryDetailView(STView):
    required_permissions = {"PATCH": "screentimefx.work", "DELETE": "screentimefx.work"}

    @extend_schema(request=TimeEntryUpdateSerializer, responses=TimeEntrySerializer, tags=TAG)
    def patch(self, request, organization_id, entry_id):
        entry = services.get_own_time_entry(request.membership, entry_id)
        s = TimeEntryUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(TimeEntrySerializer(services.update_time_entry(request.membership, entry,
                                                                       s.validated_data)).data)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, entry_id):
        entry = services.get_own_time_entry(request.membership, entry_id)
        services.delete_time_entry(request.membership, entry, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class TimerView(STView):
    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(responses={200: TimeEntrySerializer}, tags=TAG)
    def get(self, request, organization_id):
        timer = services.running_timer(request.membership)
        return Response(TimeEntrySerializer(timer).data if timer else None)


class TimerStartView(STView):
    required_permissions = {"POST": "screentimefx.work"}

    @extend_schema(request=TimerStartSerializer, responses={201: TimeEntrySerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = TimerStartSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        entry = services.start_timer(request.membership, s.validated_data)
        return Response(TimeEntrySerializer(entry).data, status=status.HTTP_201_CREATED)


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class TimerStopView(STView):
    """
    Hors transaction de requête (ATOMIC_REQUESTS) : l'abandon d'un minuteur non imputable
    (journée pleine, période verrouillée) doit être enregistré même si une erreur est renvoyée.
    Le service gère lui-même sa transaction.
    """

    required_permissions = {"POST": "screentimefx.work"}

    @extend_schema(request=None, responses=TimeEntrySerializer, tags=TAG)
    def post(self, request, organization_id):
        return Response(TimeEntrySerializer(services.stop_timer(request.membership)).data)


# ------------------------------------------------------------------ Rapports
class TimesheetView(STView):
    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(responses={200: dict}, tags=TAG,
                   parameters=[OpenApiParameter("user", str), OpenApiParameter("week", str)])
    def get(self, request, organization_id):
        from apps.identity.models import User

        user = request.user
        user_id = _uuid_param(request, "user")
        if user_id and user_id != request.user.id:
            user = User.objects.filter(id=user_id, memberships__organization=request.organization).distinct().first()
            if user is None:
                raise DomainError("Collaborateur inconnu.", code="invalid_parameter")
        day = _date_param(request, "week", services.today_for(request.organization))
        return Response(reports.timesheet(request.membership, user, reports.week_start(day)))


class TimeReportView(STView):
    required_permissions = {"GET": "screentimefx.view"}

    @extend_schema(responses={200: dict}, tags=TAG, parameters=PERIOD_PARAMS + [
        OpenApiParameter("group_by", str, enum=list(reports.REPORT_GROUPS)), OpenApiParameter("user", str),
        OpenApiParameter("project", str)])
    def get(self, request, organization_id):
        group_by = request.query_params.get("group_by", "member")
        if group_by not in reports.REPORT_GROUPS:
            raise DomainError("Regroupement invalide.", code="invalid_parameter")
        return Response(reports.time_report(request.membership, *_period(request), group_by=group_by,
                                            user_id=_uuid_param(request, "user"),
                                            project_id=_uuid_param(request, "project")))


class TimeExportView(STView):
    """Export CSV des temps du périmètre visible. Action auditée."""

    required_permissions = {"GET": "screentimefx.export"}
    throttle_scope = "screentimefx_export"

    @extend_schema(responses={(200, "text/csv"): str}, tags=TAG, parameters=PERIOD_PARAMS + [
        OpenApiParameter("user", str), OpenApiParameter("project", str)])
    def get(self, request, organization_id):
        date_from, date_to = _period(request)
        user_id, project_id = _uuid_param(request, "user"), _uuid_param(request, "project")
        content = reports.export_time_csv(request.membership, date_from, date_to, user_id=user_id,
                                          project_id=project_id)
        record("screentimefx.exported", actor=request.user, organization=request.organization,
               resource_type="screentimefx", request=request,
               metadata={"from": str(date_from), "to": str(date_to),
                         "user": str(user_id) if user_id else None, "project": str(project_id) if project_id
                         else None})
        response = HttpResponse("\ufeff" + content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="temps_{date_from:%Y%m%d}_{date_to:%Y%m%d}.csv"'
        return response

