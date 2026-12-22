"""
Endpoints Organizations / Memberships / Invitations / Dashboard.

Les vues sont volontairement minces : validation d'entrée (serializers stricts),
contrôle d'accès (OrganizationPermission), délégation aux services, sérialisation.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission, has_perm
from apps.audit.models import AuditLog
from apps.audit.serializers import AuditLogSerializer
from apps.modules_registry.services import active_module_codes
from apps.notifications.models import Notification
from apps.subscriptions.serializers import SubscriptionSerializer
from apps.subscriptions.services import entitled_module_codes, get_limit, get_live_subscription

from . import services
from .models import Invitation, Membership, Organization
from .serializers import (
    DeactivateOrganizationSerializer,
    InvitationPreviewSerializer,
    InvitationSerializer,
    InvitationTokenSerializer,
    InviteSerializer,
    MemberSerializer,
    MemberUpdateSerializer,
    MyOrganizationSerializer,
    OrganizationSerializer,
    OrganizationWriteSerializer,
)


def _my_memberships(user):
    return (Membership.objects.select_related("organization", "role")
            .prefetch_related("role__permissions")
            .filter(user=user, status=Membership.Status.ACTIVE, organization__status=Organization.Status.ACTIVE)
            .order_by("organization__name"))


class MyOrganizationsView(APIView):
    @extend_schema(responses=MyOrganizationSerializer(many=True), tags=["identity"])
    def get(self, request):
        return Response(MyOrganizationSerializer(_my_memberships(request.user), many=True).data)


class OrganizationListCreateView(APIView):
    def get_throttles(self):
        throttles = super().get_throttles()
        if self.request.method == "POST":
            self.throttle_scope = "organization_create"
        return throttles

    @extend_schema(responses=OrganizationSerializer(many=True), tags=["organizations"])
    def get(self, request):
        orgs = [m.organization for m in _my_memberships(request.user)]
        return Response(OrganizationSerializer(orgs, many=True).data)

    @extend_schema(request=OrganizationWriteSerializer, responses={201: OrganizationSerializer},
                   tags=["organizations"])
    def post(self, request):
        serializer = OrganizationWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        org = services.create_organization(request.user, serializer.validated_data, request=request)
        return Response(OrganizationSerializer(org).data, status=status.HTTP_201_CREATED)


class OrganizationDetailView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "organization.view", "PATCH": "organization.update",
                            "DELETE": "organization.delete"}

    @extend_schema(responses=OrganizationSerializer, tags=["organizations"])
    def get(self, request, organization_id):
        return Response(OrganizationSerializer(request.organization).data)

    @extend_schema(request=OrganizationWriteSerializer, responses=OrganizationSerializer, tags=["organizations"])
    def patch(self, request, organization_id):
        serializer = OrganizationWriteSerializer(request.organization, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        org = services.update_organization(request.membership, serializer.validated_data, request=request)
        return Response(OrganizationSerializer(org).data)

    @extend_schema(request=DeactivateOrganizationSerializer, responses={204: None}, tags=["organizations"])
    def delete(self, request, organization_id):
        serializer = DeactivateOrganizationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.deactivate_organization(request.membership, serializer.validated_data["confirm_slug"],
                                         request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class DashboardView(APIView):
    """Synthèse de l'espace de travail ; chaque bloc respecte les permissions du membre."""

    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "organization.view"}

    @extend_schema(responses={200: dict}, tags=["organizations"])
    def get(self, request, organization_id):
        org, membership = request.organization, request.membership
        data = {
            "organization": OrganizationSerializer(org).data,
            "role": {"id": str(membership.role.id), "name": membership.role.name, "slug": membership.role.slug},
            "permissions": sorted(membership.role.permission_codenames()),
            "modules": {"active": sorted(active_module_codes(org)), "entitled": sorted(entitled_module_codes(org))},
            "unread_notifications": Notification.objects.filter(user=request.user, is_read=False).count(),
        }
        if has_perm(membership, "members.view"):
            data["members"] = {
                "active": Membership.objects.filter(organization=org, status=Membership.Status.ACTIVE).count(),
                "pending_invitations": Invitation.objects.filter(organization=org,
                                                                 status=Invitation.Status.PENDING).count(),
                "max_users": get_limit(org, "max_users"),
            }
        if has_perm(membership, "subscriptions.view"):
            sub = get_live_subscription(org)
            data["subscription"] = SubscriptionSerializer(sub).data if sub else None
        if has_perm(membership, "audit.view"):
            recent = AuditLog.objects.filter(organization=org).select_related("actor")[:8]
            data["recent_activity"] = AuditLogSerializer(recent, many=True).data
        return Response(data)


class MemberListView(ListAPIView):
    serializer_class = MemberSerializer
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "members.view"}

    @extend_schema(tags=["members"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return (Membership.objects.select_related("user", "role")
                .filter(organization=self.request.organization,
                        status__in=[Membership.Status.ACTIVE, Membership.Status.SUSPENDED]))


class MemberInviteView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"POST": "members.invite"}
    throttle_scope = "invitations"

    @extend_schema(request=InviteSerializer, responses={201: InvitationSerializer}, tags=["members"])
    def post(self, request, organization_id):
        serializer = InviteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = services.invite_member(request.membership, request=request, **serializer.validated_data)
        return Response(InvitationSerializer(invitation).data, status=status.HTTP_201_CREATED)


class MemberDetailView(APIView):
    permission_classes = [OrganizationPermission]
    # DELETE : tout membre peut quitter l'organisation ; retirer AUTRUI exige
    # members.remove, vérifié dans le service.
    required_permissions = {"PATCH": "members.update", "DELETE": "organization.view"}

    @extend_schema(request=MemberUpdateSerializer, responses=MemberSerializer, tags=["members"])
    def patch(self, request, organization_id, member_id):
        serializer = MemberUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        member = services.change_member_role(request.membership, member_id, serializer.validated_data["role_id"],
                                             request=request)
        return Response(MemberSerializer(member).data)

    @extend_schema(responses={204: None}, tags=["members"])
    def delete(self, request, organization_id, member_id):
        services.remove_member(request.membership, member_id, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class InvitationListView(ListAPIView):
    serializer_class = InvitationSerializer
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "members.view"}

    @extend_schema(tags=["members"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return (Invitation.objects.select_related("role", "invited_by")
                .filter(organization=self.request.organization, status=Invitation.Status.PENDING))


class InvitationResendView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"POST": "members.invite"}
    throttle_scope = "invitations"

    @extend_schema(request=None, responses=InvitationSerializer, tags=["members"])
    def post(self, request, organization_id, invitation_id):
        invitation = services.resend_invitation(request.membership, invitation_id, request=request)
        return Response(InvitationSerializer(invitation).data)


class InvitationRevokeView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"POST": "members.invite"}

    @extend_schema(request=None, responses=InvitationSerializer, tags=["members"])
    def post(self, request, organization_id, invitation_id):
        invitation = services.revoke_invitation(request.membership, invitation_id, request=request)
        return Response(InvitationSerializer(invitation).data)


class InvitationPreviewView(APIView):
    """Le token circule dans le corps POST (jamais dans l'URL : pas de fuite via logs ni Referer)."""

    throttle_scope = "invitation_accept"

    @extend_schema(request=InvitationTokenSerializer, responses=InvitationPreviewSerializer, tags=["invitations"])
    def post(self, request):
        serializer = InvitationTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation = services.preview_invitation(serializer.validated_data["token"])
        return Response(InvitationPreviewSerializer(invitation).data)


class InvitationAcceptView(APIView):
    throttle_scope = "invitation_accept"

    @extend_schema(request=InvitationTokenSerializer, responses=MyOrganizationSerializer, tags=["invitations"])
    def post(self, request):
        serializer = InvitationTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        membership = services.accept_invitation(request.user, serializer.validated_data["token"], request=request)
        return Response(MyOrganizationSerializer(membership).data, status=status.HTTP_201_CREATED)
