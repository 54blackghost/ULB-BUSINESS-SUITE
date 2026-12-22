from rest_framework import serializers

from common.serializers import StrictSerializer

from .models import Permission, Role


class PermissionSerializer(serializers.ModelSerializer):
    class Meta:
        model = Permission
        fields = ["codename", "name", "module", "description"]
        read_only_fields = fields


class RoleSerializer(serializers.ModelSerializer):
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = ["id", "name", "slug", "description", "is_system", "rank", "permissions", "created_at"]
        read_only_fields = fields

    def get_permissions(self, obj) -> list[str]:
        return sorted(p.codename for p in obj.permissions.all())


class RoleWriteSerializer(StrictSerializer):
    name = serializers.CharField(min_length=2, max_length=100)
    description = serializers.CharField(max_length=1000, allow_blank=True, required=False, default="")
    permissions = serializers.ListField(child=serializers.CharField(max_length=100), max_length=200,
                                        allow_empty=True)
