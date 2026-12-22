from django.urls import path

from .views import PermissionListView, RoleDetailView, RoleListCreateView

urlpatterns = [
    path("permissions/", PermissionListView.as_view(), name="permissions"),
    path("organizations/<uuid:organization_id>/roles/", RoleListCreateView.as_view(), name="roles"),
    path("organizations/<uuid:organization_id>/roles/<uuid:role_id>/", RoleDetailView.as_view(), name="role-detail"),
]
