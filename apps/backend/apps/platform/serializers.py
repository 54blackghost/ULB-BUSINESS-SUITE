from rest_framework import serializers

from apps.audit.models import AuditLog
from apps.identity.models import User
from apps.identity.serializers import UserPublicSerializer
from apps.organizations.models import Membership, Organization
from apps.subscriptions.models import Plan
from apps.subscriptions.serializers import SubscriptionSerializer
from common.serializers import StrictSerializer

from . import catalog
from .models import PlatformStaff

# ----------------------------------------------------------------------------- entrées


class ReasonSerializer(StrictSerializer):
    """Toute action de modération est motivée : le motif est conservé dans l'audit."""

    reason = serializers.CharField(min_length=5, max_length=500, trim_whitespace=True)


class GrantStaffSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)
    role = serializers.ChoiceField(choices=PlatformStaff.Role.choices)


class ChangeStaffRoleSerializer(StrictSerializer):
    role = serializers.ChoiceField(choices=PlatformStaff.Role.choices)


class AssignPlanSerializer(StrictSerializer):
    plan_code = serializers.SlugField(max_length=50)
    period_days = serializers.IntegerField(min_value=1, max_value=3650, required=False, allow_null=True)
    reason = serializers.CharField(min_length=5, max_length=500, trim_whitespace=True)


# ----------------------------------------------------------------------------- sorties


class PlatformMeSerializer(serializers.Serializer):
    user_id = serializers.UUIDField()
    role = serializers.CharField()
    role_label = serializers.CharField()
    permissions = serializers.ListField(child=serializers.CharField())
    mfa_verified = serializers.BooleanField()
    mfa_age_minutes = serializers.IntegerField(allow_null=True)


class StaffUserSerializer(UserPublicSerializer):
    class Meta(UserPublicSerializer.Meta):
        fields = [*UserPublicSerializer.Meta.fields, "mfa_enabled", "is_active"]
        read_only_fields = fields


class PlatformStaffSerializer(serializers.ModelSerializer):
    user = StaffUserSerializer(read_only=True)
    granted_by = UserPublicSerializer(read_only=True)
    role_label = serializers.SerializerMethodField()

    class Meta:
        model = PlatformStaff
        fields = ["id", "user", "role", "role_label", "is_active", "granted_by", "revoked_at", "created_at"]
        read_only_fields = fields

    def get_role_label(self, obj) -> str:
        return catalog.ROLE_LABELS.get(obj.role, obj.role)


class PlanSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Plan
        fields = ["code", "name", "price", "currency", "billing_interval", "is_public", "limits"]
        read_only_fields = fields


class PlatformOrganizationSerializer(serializers.ModelSerializer):
    member_count = serializers.IntegerField(read_only=True)
    subscription = serializers.SerializerMethodField()

    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "legal_name", "email", "phone", "country_code", "city", "sector", "status",
                  "require_mfa", "member_count", "subscription", "created_at", "deactivated_at"]
        read_only_fields = fields

    def get_subscription(self, obj) -> dict | None:
        from apps.subscriptions.services import get_live_subscription

        sub = get_live_subscription(obj)
        if sub is None:
            return None
        return {"plan_code": sub.plan.code, "plan_name": sub.plan.name, "status": sub.status,
                "current_period_end": sub.current_period_end}


class PlatformMemberSerializer(serializers.ModelSerializer):
    user = StaffUserSerializer(read_only=True)
    role = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ["id", "user", "role", "status", "joined_at"]
        read_only_fields = fields

    def get_role(self, obj) -> dict:
        return {"name": obj.role.name, "slug": obj.role.slug}


class PlatformOrganizationDetailSerializer(PlatformOrganizationSerializer):
    subscription = serializers.SerializerMethodField()
    members = serializers.SerializerMethodField()
    modules = serializers.SerializerMethodField()

    class Meta(PlatformOrganizationSerializer.Meta):
        fields = [*PlatformOrganizationSerializer.Meta.fields, "address", "timezone", "default_currency",
                  "members", "modules", "updated_at"]
        read_only_fields = fields

    def get_subscription(self, obj) -> dict | None:
        from apps.subscriptions.services import get_live_subscription

        sub = get_live_subscription(obj)
        return SubscriptionSerializer(sub).data if sub else None

    def get_members(self, obj) -> list:
        qs = (Membership.objects.select_related("user", "role")
              .filter(organization=obj).exclude(status=Membership.Status.REMOVED).order_by("-role__rank", "joined_at"))
        return PlatformMemberSerializer(qs[:200], many=True).data

    def get_modules(self, obj) -> list[str]:
        from apps.modules_registry.services import active_module_codes

        return sorted(active_module_codes(obj))


class PlatformUserSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    organization_count = serializers.IntegerField(read_only=True)
    platform_role = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ["id", "email", "email_verified", "first_name", "last_name", "full_name", "avatar_url",
                  "mfa_enabled", "is_active", "organization_count", "platform_role", "created_at"]
        read_only_fields = fields

    def get_platform_role(self, obj) -> str | None:
        staff = getattr(obj, "platform_staff", None)
        return staff.role if staff and staff.is_active else None


class UserMembershipSerializer(serializers.ModelSerializer):
    organization = serializers.SerializerMethodField()
    role = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ["id", "organization", "role", "status", "joined_at"]
        read_only_fields = fields

    def get_organization(self, obj) -> dict:
        return {"id": str(obj.organization_id), "name": obj.organization.name, "status": obj.organization.status}

    def get_role(self, obj) -> dict:
        return {"name": obj.role.name, "slug": obj.role.slug}


class PlatformUserDetailSerializer(PlatformUserSerializer):
    memberships = serializers.SerializerMethodField()

    class Meta(PlatformUserSerializer.Meta):
        fields = [*PlatformUserSerializer.Meta.fields, "memberships"]
        read_only_fields = fields

    def get_memberships(self, obj) -> list:
        qs = Membership.objects.select_related("organization", "role").filter(user=obj).order_by("-joined_at")
        return UserMembershipSerializer(qs, many=True).data


class PlatformAuditLogSerializer(serializers.ModelSerializer):
    actor = UserPublicSerializer(read_only=True)
    organization = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = ["id", "action", "actor", "organization", "resource_type", "resource_id", "metadata",
                  "ip_address", "created_at"]
        read_only_fields = fields

    def get_organization(self, obj) -> dict | None:
        if obj.organization_id is None:
            return None
        return {"id": str(obj.organization_id), "name": obj.organization.name}
