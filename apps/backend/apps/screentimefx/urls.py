from django.urls import path

from . import views

base = "organizations/<uuid:organization_id>/screentimefx/"
project = f"{base}projects/<uuid:project_id>/"
task = f"{base}tasks/<uuid:task_id>/"

urlpatterns = [
    path(f"{base}dashboard/", views.DashboardView.as_view(), name="screentimefx-dashboard"),
    path(f"{base}settings/", views.SettingsView.as_view(), name="screentimefx-settings"),
    path(f"{base}members/", views.MembersView.as_view(), name="screentimefx-members"),
    path(f"{base}projects/", views.ProjectListCreateView.as_view(), name="screentimefx-projects"),
    path(project, views.ProjectDetailView.as_view(), name="screentimefx-project"),
    path(f"{project}board/", views.ProjectBoardView.as_view(), name="screentimefx-project-board"),
    path(f"{project}members/", views.ProjectMembersView.as_view(), name="screentimefx-project-members"),
    path(f"{project}members/<uuid:user_id>/", views.ProjectMemberDetailView.as_view(),
         name="screentimefx-project-member"),
    path(f"{project}tasks/", views.ProjectTaskCreateView.as_view(), name="screentimefx-project-tasks"),
    path(f"{base}tasks/", views.TaskListView.as_view(), name="screentimefx-tasks"),
    path(task, views.TaskDetailView.as_view(), name="screentimefx-task"),
    path(f"{task}move/", views.TaskMoveView.as_view(), name="screentimefx-task-move"),
    path(f"{task}comments/", views.TaskCommentsView.as_view(), name="screentimefx-task-comments"),
    path(f"{base}time-entries/", views.TimeEntryListCreateView.as_view(), name="screentimefx-time-entries"),
    path(f"{base}time-entries/<uuid:entry_id>/", views.TimeEntryDetailView.as_view(),
         name="screentimefx-time-entry"),
    path(f"{base}timer/", views.TimerView.as_view(), name="screentimefx-timer"),
    path(f"{base}timer/start/", views.TimerStartView.as_view(), name="screentimefx-timer-start"),
    path(f"{base}timer/stop/", views.TimerStopView.as_view(), name="screentimefx-timer-stop"),
    path(f"{base}timesheet/", views.TimesheetView.as_view(), name="screentimefx-timesheet"),
    path(f"{base}reports/time/", views.TimeReportView.as_view(), name="screentimefx-report-time"),
    path(f"{base}exports/time.csv", views.TimeExportView.as_view(), name="screentimefx-export-time"),
]
