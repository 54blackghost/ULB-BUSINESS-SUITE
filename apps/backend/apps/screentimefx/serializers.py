from rest_framework import serializers

from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictSerializer

from .models import MAX_DAY_MINUTES, Project, ScreenTimeSettings, Task, TaskComment, TimeEntry

COLOR = r"^#[0-9a-fA-F]{6}$"


class ScreenTimeSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ScreenTimeSettings
        fields = ["workday_minutes", "time_lock_days"]
        read_only_fields = fields


class ScreenTimeSettingsWriteSerializer(StrictSerializer):
    workday_minutes = serializers.IntegerField(min_value=60, max_value=MAX_DAY_MINUTES, required=False)
    time_lock_days = serializers.IntegerField(min_value=0, max_value=365, required=False)


class ProjectSerializer(serializers.ModelSerializer):
    owner = UserPublicSerializer(read_only=True)
    open_tasks = serializers.IntegerField(read_only=True, default=0)
    done_tasks = serializers.IntegerField(read_only=True, default=0)
    members_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Project
        fields = ["id", "name", "description", "color", "status", "owner", "open_tasks", "done_tasks",
                  "members_count", "created_at", "updated_at"]
        read_only_fields = fields


class ProjectCreateSerializer(StrictSerializer):
    name = serializers.CharField(min_length=2, max_length=150)
    description = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    color = serializers.RegexField(COLOR, required=False)
    owner_id = serializers.UUIDField(required=False)
    member_ids = serializers.ListField(child=serializers.UUIDField(), required=False, max_length=100)


class ProjectUpdateSerializer(StrictSerializer):
    name = serializers.CharField(min_length=2, max_length=150, required=False)
    description = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    color = serializers.RegexField(COLOR, required=False)
    owner_id = serializers.UUIDField(required=False)
    status = serializers.ChoiceField(choices=Project.Status.choices, required=False)


class MemberInputSerializer(StrictSerializer):
    user_id = serializers.UUIDField()


class _ProjectRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = ["id", "name", "color", "status"]
        read_only_fields = fields


class TaskSerializer(serializers.ModelSerializer):
    project = _ProjectRefSerializer(read_only=True)
    assignee = UserPublicSerializer(read_only=True)
    spent_minutes = serializers.IntegerField(read_only=True, default=0)
    comments_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Task
        fields = ["id", "project", "title", "description", "status", "priority", "assignee", "due_date",
                  "estimate_minutes", "spent_minutes", "comments_count", "position", "completed_at",
                  "created_at", "updated_at"]
        read_only_fields = fields


class TaskDetailSerializer(TaskSerializer):
    created_by = UserPublicSerializer(read_only=True)
    completed_by = UserPublicSerializer(read_only=True)

    class Meta(TaskSerializer.Meta):
        fields = TaskSerializer.Meta.fields + ["created_by", "completed_by"]
        read_only_fields = fields


class TaskCreateSerializer(StrictSerializer):
    title = serializers.CharField(min_length=2, max_length=200)
    description = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    status = serializers.ChoiceField(choices=Task.Status.choices, required=False)
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    estimate_minutes = serializers.IntegerField(min_value=1, max_value=100_000, required=False, allow_null=True)


class TaskUpdateSerializer(StrictSerializer):
    title = serializers.CharField(min_length=2, max_length=200, required=False)
    description = serializers.CharField(max_length=5000, required=False, allow_blank=True)
    status = serializers.ChoiceField(choices=Task.Status.choices, required=False)
    priority = serializers.ChoiceField(choices=Task.Priority.choices, required=False)
    assignee_id = serializers.UUIDField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    estimate_minutes = serializers.IntegerField(min_value=1, max_value=100_000, required=False, allow_null=True)


class TaskMoveSerializer(StrictSerializer):
    status = serializers.ChoiceField(choices=Task.Status.choices)
    position = serializers.IntegerField(min_value=0, max_value=10_000)


class CommentSerializer(serializers.ModelSerializer):
    author = UserPublicSerializer(read_only=True)

    class Meta:
        model = TaskComment
        fields = ["id", "author", "body", "created_at"]
        read_only_fields = fields


class CommentInputSerializer(StrictSerializer):
    body = serializers.CharField(min_length=1, max_length=2000)


class _TaskRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Task
        fields = ["id", "title", "status"]
        read_only_fields = fields


class TimeEntrySerializer(serializers.ModelSerializer):
    user = UserPublicSerializer(read_only=True)
    project = _ProjectRefSerializer(read_only=True)
    task = _TaskRefSerializer(read_only=True)
    is_running = serializers.BooleanField(read_only=True)

    class Meta:
        model = TimeEntry
        fields = ["id", "user", "project", "task", "date", "minutes", "note", "source", "started_at", "ended_at",
                  "is_running", "created_at"]
        read_only_fields = fields


class TimeEntryCreateSerializer(StrictSerializer):
    project_id = serializers.UUIDField()
    task_id = serializers.UUIDField(required=False, allow_null=True)
    date = serializers.DateField()
    minutes = serializers.IntegerField(min_value=1, max_value=MAX_DAY_MINUTES)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class TimeEntryUpdateSerializer(StrictSerializer):
    project_id = serializers.UUIDField(required=False)
    task_id = serializers.UUIDField(required=False, allow_null=True)
    date = serializers.DateField(required=False)
    minutes = serializers.IntegerField(min_value=1, max_value=MAX_DAY_MINUTES, required=False)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True)


class TimerStartSerializer(StrictSerializer):
    project_id = serializers.UUIDField()
    task_id = serializers.UUIDField(required=False, allow_null=True)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
