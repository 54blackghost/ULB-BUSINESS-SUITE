from django.urls import path

from . import views

p = "platform/"

urlpatterns = [
    path(f"{p}me/", views.PlatformMeView.as_view(), name="platform-me"),
    path(f"{p}overview/", views.PlatformOverviewView.as_view(), name="platform-overview"),
    path(f"{p}organizations/", views.PlatformOrganizationListView.as_view(), name="platform-organizations"),
    path(f"{p}organizations/<uuid:organization_id>/", views.PlatformOrganizationDetailView.as_view(),
         name="platform-organization-detail"),
    path(f"{p}organizations/<uuid:organization_id>/suspend/", views.PlatformOrganizationSuspendView.as_view(),
         name="platform-organization-suspend"),
    path(f"{p}organizations/<uuid:organization_id>/reactivate/", views.PlatformOrganizationReactivateView.as_view(),
         name="platform-organization-reactivate"),
    path(f"{p}organizations/<uuid:organization_id>/subscription/", views.PlatformOrganizationPlanView.as_view(),
         name="platform-organization-plan"),
    path(f"{p}plans/", views.PlatformPlanListView.as_view(), name="platform-plans"),
    path(f"{p}users/", views.PlatformUserListView.as_view(), name="platform-users"),
    path(f"{p}users/<uuid:user_id>/", views.PlatformUserDetailView.as_view(), name="platform-user-detail"),
    path(f"{p}users/<uuid:user_id>/deactivate/", views.PlatformUserDeactivateView.as_view(),
         name="platform-user-deactivate"),
    path(f"{p}users/<uuid:user_id>/reactivate/", views.PlatformUserReactivateView.as_view(),
         name="platform-user-reactivate"),
    path(f"{p}staff/", views.PlatformStaffListView.as_view(), name="platform-staff"),
    path(f"{p}staff/<uuid:staff_id>/", views.PlatformStaffDetailView.as_view(), name="platform-staff-detail"),
    path(f"{p}audit-logs/", views.PlatformAuditLogListView.as_view(), name="platform-audit-logs"),
]
