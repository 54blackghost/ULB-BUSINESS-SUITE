"""
API de la console d'administration ULB (`/api/v1/platform/...`).

Vues minces : PlatformPermission (équipe ULB + 2FA + permission du rôle),
validation stricte, délégation aux services, sérialisation.
"""

from django.db.models import Count, Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.identity import mfa
from apps.identity.models import User
from apps.organizations.models import Membership, Organization
from apps.subscriptions.models import Plan
from common.exceptions import NotFoundError

from . import catalog, services
from .models import PlatformStaff
from .permissions import PlatformPermission
from .serializers import (
    AssignPlanSerializer,
    ChangeStaffRoleSerializer,
    GrantStaffSerializer,
    PlanSummarySerializer,
    PlatformAuditLogSerializer,
    PlatformMeSerializer,
    PlatformOrganizationDetailSerializer,
    PlatformOrganizationSerializer,
    PlatformStaffSerializer,
    PlatformUserDetailSerializer,
    PlatformUserSerializer,
    ReasonSerializer,
)

TAG = ["platform"]


def _search_term(request, max_len: int = 100) -> str:
    return (request.query_params.get("search") or "").strip()[:max_len]


class PlatformMeView(APIView):
    """Rôle ULB et état 2FA de la session. Seule route accessible avant la 2FA."""

    permission_classes = [PlatformPermission]
    platform_mfa_exempt = True

    @extend_schema(responses=PlatformMeSerializer, tags=TAG)
    def get(self, request):
        staff = request.platform_staff
        age = mfa.second_factor_age(request)
        return Response(PlatformMeSerializer({
            "user_id": staff.user_id, "role": staff.role, "role_label": catalog.ROLE_LABELS[staff.role],
            "permissions": sorted(staff.permissions), "mfa_verified": age is not None, "mfa_age_minutes": age,
        }).data)


class PlatformOverviewView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.overview.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request):
        return Response(services.overview())


# --------------------------------------------------------------------------- organisations
class PlatformOrganizationListView(ListAPIView):
    serializer_class = PlatformOrganizationSerializer
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.organizations.view"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("search", str), OpenApiParameter("status", str)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.organizations_queryset().order_by("-created_at")
        term = _search_term(self.request)
        if term:
            qs = qs.filter(Q(name__icontains=term) | Q(slug__icontains=term) | Q(legal_name__icontains=term)
                           | Q(email__icontains=term))
        org_status = self.request.query_params.get("status")
        if org_status in Organization.Status.values:
            qs = qs.filter(status=org_status)
        return qs


class PlatformOrganizationDetailView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.organizations.view"}

    @extend_schema(responses=PlatformOrganizationDetailSerializer, tags=TAG)
    def get(self, request, organization_id):
        org = services.organizations_queryset().filter(id=organization_id).first()
        if org is None:
            raise NotFoundError("Organisation introuvable.", code="organization_not_found")
        return Response(PlatformOrganizationDetailSerializer(org).data)


def _org_response(organization_id):
    org = services.organizations_queryset().get(id=organization_id)
    return Response(PlatformOrganizationDetailSerializer(org).data)


class PlatformOrganizationSuspendView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"POST": "platform.organizations.manage"}

    @extend_schema(request=ReasonSerializer, responses=PlatformOrganizationDetailSerializer, tags=TAG)
    def post(self, request, organization_id):
        s = ReasonSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.suspend_organization(request.platform_staff, organization_id, s.validated_data["reason"],
                                      request=request)
        return _org_response(organization_id)


class PlatformOrganizationReactivateView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"POST": "platform.organizations.manage"}

    @extend_schema(request=ReasonSerializer, responses=PlatformOrganizationDetailSerializer, tags=TAG)
    def post(self, request, organization_id):
        s = ReasonSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.reactivate_organization(request.platform_staff, organization_id, s.validated_data["reason"],
                                         request=request)
        return _org_response(organization_id)


class PlatformOrganizationPlanView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"POST": "platform.subscriptions.manage"}

    @extend_schema(request=AssignPlanSerializer, responses=PlatformOrganizationDetailSerializer, tags=TAG)
    def post(self, request, organization_id):
        s = AssignPlanSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.set_organization_plan(request.platform_staff, organization_id,
                                       plan_code=s.validated_data["plan_code"],
                                       period_days=s.validated_data.get("period_days"),
                                       reason=s.validated_data["reason"], request=request)
        return _org_response(organization_id)


class PlatformPlanListView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.organizations.view"}

    @extend_schema(responses=PlanSummarySerializer(many=True), tags=TAG)
    def get(self, request):
        return Response(PlanSummarySerializer(Plan.objects.filter(is_active=True), many=True).data)


# --------------------------------------------------------------------------- utilisateurs
def _users_queryset():
    return (User.objects.filter(clerk_user_id__isnull=False).select_related("platform_staff")
            .annotate(organization_count=Count("memberships",
                                               filter=Q(memberships__status=Membership.Status.ACTIVE))))


class PlatformUserListView(ListAPIView):
    serializer_class = PlatformUserSerializer
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.users.view"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("search", str), OpenApiParameter("status", str)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = _users_queryset().order_by("-created_at")
        term = _search_term(self.request)
        if term:
            qs = qs.filter(Q(email__icontains=term) | Q(first_name__icontains=term) | Q(last_name__icontains=term))
        user_status = self.request.query_params.get("status")
        if user_status in ("active", "inactive"):
            qs = qs.filter(is_active=user_status == "active")
        return qs


class PlatformUserDetailView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.users.view"}

    @extend_schema(responses=PlatformUserDetailSerializer, tags=TAG)
    def get(self, request, user_id):
        user = _users_queryset().filter(id=user_id).first()
        if user is None:
            raise NotFoundError("Utilisateur introuvable.", code="user_not_found")
        return Response(PlatformUserDetailSerializer(user).data)


class _UserStateView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"POST": "platform.users.manage"}
    activate = True

    @extend_schema(request=ReasonSerializer, responses=PlatformUserDetailSerializer, tags=TAG)
    def post(self, request, user_id):
        s = ReasonSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.set_user_active(request.platform_staff, user_id, active=self.activate,
                                 reason=s.validated_data["reason"], request=request)
        return Response(PlatformUserDetailSerializer(_users_queryset().get(id=user_id)).data)


class PlatformUserDeactivateView(_UserStateView):
    activate = False


class PlatformUserReactivateView(_UserStateView):
    activate = True


# --------------------------------------------------------------------------- équipe ULB
class PlatformStaffListView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.staff.view", "POST": "platform.staff.manage"}

    @extend_schema(responses=PlatformStaffSerializer(many=True), tags=TAG)
    def get(self, request):
        qs = PlatformStaff.objects.select_related("user", "granted_by").order_by("-is_active", "created_at")
        return Response(PlatformStaffSerializer(qs, many=True).data)

    @extend_schema(request=GrantStaffSerializer, responses={201: PlatformStaffSerializer}, tags=TAG)
    def post(self, request):
        s = GrantStaffSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        staff = services.grant_staff(request.platform_staff, request=request, **s.validated_data)
        return Response(PlatformStaffSerializer(staff).data, status=status.HTTP_201_CREATED)


class PlatformStaffDetailView(APIView):
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"PATCH": "platform.staff.manage", "DELETE": "platform.staff.manage"}

    @extend_schema(request=ChangeStaffRoleSerializer, responses=PlatformStaffSerializer, tags=TAG)
    def patch(self, request, staff_id):
        s = ChangeStaffRoleSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        staff = services.change_staff_role(request.platform_staff, staff_id, s.validated_data["role"],
                                           request=request)
        return Response(PlatformStaffSerializer(staff).data)

    @extend_schema(responses=PlatformStaffSerializer, tags=TAG)
    def delete(self, request, staff_id):
        staff = services.revoke_staff(request.platform_staff, staff_id, request=request)
        return Response(PlatformStaffSerializer(staff).data)


# --------------------------------------------------------------------------- audit global
class PlatformAuditLogListView(ListAPIView):
    serializer_class = PlatformAuditLogSerializer
    permission_classes = [PlatformPermission]
    required_platform_permissions = {"GET": "platform.audit.view"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("action", str), OpenApiParameter("organization", str),
                                         OpenApiParameter("scope", str, description="platform = actions ULB")])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        import uuid

        qs = AuditLog.objects.select_related("actor", "organization")
        params = self.request.query_params
        if params.get("scope") == "platform":
            qs = qs.filter(action__startswith="platform.")
        action = (params.get("action") or "")[:100]
        if action:
            qs = qs.filter(action=action)
        org = params.get("organization")
        if org:
            try:
                qs = qs.filter(organization_id=uuid.UUID(org))
            except ValueError:
                return qs.none()
        return qs
