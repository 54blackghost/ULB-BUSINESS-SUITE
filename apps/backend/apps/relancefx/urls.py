from django.urls import path

from . import views

base = "organizations/<uuid:organization_id>/relancefx/"

urlpatterns = [
    path(f"{base}pipeline/", views.PipelineView.as_view(), name="relancefx-pipeline"),
    path(f"{base}members/", views.AssignableMembersView.as_view(), name="relancefx-members"),
    path(f"{base}stats/", views.StatsView.as_view(), name="relancefx-stats"),
    path(f"{base}stages/", views.StageListCreateView.as_view(), name="relancefx-stages"),
    path(f"{base}stages/reorder/", views.StageReorderView.as_view(), name="relancefx-stages-reorder"),
    path(f"{base}stages/<uuid:stage_id>/", views.StageDetailView.as_view(), name="relancefx-stage"),
    path(f"{base}leads/", views.LeadListCreateView.as_view(), name="relancefx-leads"),
    path(f"{base}leads/<uuid:lead_id>/", views.LeadDetailView.as_view(), name="relancefx-lead"),
    path(f"{base}leads/<uuid:lead_id>/move/", views.LeadMoveView.as_view(), name="relancefx-lead-move"),
    path(f"{base}leads/<uuid:lead_id>/activities/", views.LeadActivityView.as_view(), name="relancefx-activities"),
    path(f"{base}leads/<uuid:lead_id>/followups/", views.LeadFollowUpView.as_view(), name="relancefx-lead-followups"),
    path(f"{base}followups/", views.FollowUpListView.as_view(), name="relancefx-followups"),
    path(f"{base}followups/<uuid:followup_id>/", views.FollowUpDetailView.as_view(), name="relancefx-followup"),
    path(f"{base}followups/<uuid:followup_id>/complete/", views.FollowUpCompleteView.as_view(),
         name="relancefx-followup-complete"),
]
