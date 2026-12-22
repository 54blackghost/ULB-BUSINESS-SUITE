from django.urls import path

from . import views

org = "organizations/<uuid:organization_id>/"

urlpatterns = [
    path("me/organizations/", views.MyOrganizationsView.as_view(), name="me-organizations"),
    path("organizations/", views.OrganizationListCreateView.as_view(), name="organizations"),
    path(org, views.OrganizationDetailView.as_view(), name="organization-detail"),
    path(f"{org}dashboard/", views.DashboardView.as_view(), name="organization-dashboard"),
    path(f"{org}members/", views.MemberListView.as_view(), name="members"),
    path(f"{org}members/invite/", views.MemberInviteView.as_view(), name="members-invite"),
    path(f"{org}members/<uuid:member_id>/", views.MemberDetailView.as_view(), name="member-detail"),
    path(f"{org}invitations/", views.InvitationListView.as_view(), name="invitations"),
    path(f"{org}invitations/<uuid:invitation_id>/resend/", views.InvitationResendView.as_view(),
         name="invitation-resend"),
    path(f"{org}invitations/<uuid:invitation_id>/revoke/", views.InvitationRevokeView.as_view(),
         name="invitation-revoke"),
    path("invitations/preview/", views.InvitationPreviewView.as_view(), name="invitation-preview"),
    path("invitations/accept/", views.InvitationAcceptView.as_view(), name="invitation-accept"),
]
