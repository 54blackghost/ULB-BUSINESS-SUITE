from django.contrib import admin

from .models import Project, Task, TimeEntry


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = ("name", "organization", "status", "owner", "created_at")
    list_filter = ("status",)
    search_fields = ("name",)
    raw_id_fields = ("organization", "owner", "created_by")


@admin.register(Task)
class TaskAdmin(admin.ModelAdmin):
    list_display = ("title", "project", "status", "priority", "assignee", "due_date")
    list_filter = ("status", "priority")
    search_fields = ("title",)
    raw_id_fields = ("organization", "project", "assignee", "completed_by", "created_by")


@admin.register(TimeEntry)
class TimeEntryAdmin(admin.ModelAdmin):
    """Temps déclarés par les collaborateurs : consultables, jamais réécrits depuis l'admin."""

    list_display = ("date", "user", "project", "task", "minutes", "source", "organization")
    list_filter = ("source",)
    raw_id_fields = ("organization", "user", "project", "task")

    def has_change_permission(self, request, obj=None):
        return False

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
