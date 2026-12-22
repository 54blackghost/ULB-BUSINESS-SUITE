from django.urls import path

from . import views

base = "organizations/<uuid:organization_id>/teambox/"

urlpatterns = [
    path(f"{base}stats/", views.TeamBoxStatsView.as_view(), name="teambox-stats"),
    path(f"{base}agents/", views.AgentListView.as_view(), name="teambox-agents"),
    path(f"{base}conversations/", views.ConversationListCreateView.as_view(), name="teambox-conversations"),
    path(f"{base}conversations/<uuid:conversation_id>/", views.ConversationDetailView.as_view(),
         name="teambox-conversation"),
    path(f"{base}conversations/<uuid:conversation_id>/assign/", views.ConversationAssignView.as_view(),
         name="teambox-assign"),
    path(f"{base}conversations/<uuid:conversation_id>/messages/", views.MessageListCreateView.as_view(),
         name="teambox-messages"),
]
