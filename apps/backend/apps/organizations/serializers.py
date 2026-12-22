from rest_framework import serializers

from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictModelSerializer, StrictSerializer

from .models import Invitation, Membership, Organization

ORG_WRITABLE_FIELDS = ["name", "legal_name", "logo_url", "email", "phone", "country_code", "city", "address",
                       "default_currency", "timezone", "sector", "require_mfa"]


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "slug", *ORG_WRITABLE_FIELDS, "status", "created_at", "updated_at"]
        read_only_fields = fields


class OrganizationWriteSerializer(StrictModelSerializer):
    class Meta:
        model = Organization
        fields = ORG_WRITABLE_FIELDS
        extra_kwargs = {"name": {"min_length": 2}}

    def validate_logo_url(self, value: str) -> str:
        if value and not value.startswith("https://"):
            raise serializers.ValidationError("Le logo doit être servi en https.")
        return value

    def validate_country_code(self, value: str) -> str:
        return value.upper()

    def validate_default_currency(self, value: str) -> str:
        return value.upper()

    def validate_phone(self, value: str) -> str:
        allowed = set("+0123456789 ().-")
        if value and not set(value) <= allowed:
            raise serializers.ValidationError("Numéro de téléphone invalide.")
        return value


class RoleSummarySerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    slug = serializers.CharField()


class MyOrganizationSerializer(serializers.ModelSerializer):
    """Une adhésion de l'utilisateur courant, avec ses permissions (indications pour l'UI uniquement)."""

    membership_id = serializers.UUIDField(source="id")
    organization = OrganizationSerializer()
    role = RoleSummarySerializer()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Membership
        fields = ["membership_id", "organization", "role", "permissions", "joined_at"]
        read_only_fields = fields

    def get_permissions(self, obj) -> list[str]:
        return sorted(obj.role.permission_codenames())


class MemberSerializer(serializers.ModelSerializer):
    user = UserPublicSerializer()
    role = RoleSummarySerializer()

    class Meta:
        model = Membership
        fields = ["id", "user", "role", "status", "joined_at"]
        read_only_fields = fields


class MemberUpdateSerializer(StrictSerializer):
    role_id = serializers.UUIDField()


class InviteSerializer(StrictSerializer):
    email = serializers.EmailField(max_length=254)
    role_id = serializers.UUIDField()


class InvitationSerializer(serializers.ModelSerializer):
    role = RoleSummarySerializer()
    invited_by = UserPublicSerializer()

    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "status", "expires_at", "invited_by", "send_count", "created_at"]
        read_only_fields = fields


class InvitationTokenSerializer(StrictSerializer):
    token = serializers.CharField(min_length=20, max_length=128)


class InvitationPreviewSerializer(serializers.Serializer):
    organization_name = serializers.CharField(source="organization.name")
    organization_logo_url = serializers.CharField(source="organization.logo_url")
    role_name = serializers.CharField(source="role.name")
    invited_email = serializers.EmailField(source="email")
    invited_by_name = serializers.SerializerMethodField()
    expires_at = serializers.DateTimeField()

    def get_invited_by_name(self, obj) -> str:
        return obj.invited_by.full_name if obj.invited_by else ""


class DeactivateOrganizationSerializer(StrictSerializer):
    confirm_slug = serializers.CharField(max_length=80)
