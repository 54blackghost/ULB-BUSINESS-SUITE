from rest_framework import serializers

from .models import Module


class ModuleSerializer(serializers.ModelSerializer):
    requires = serializers.SlugRelatedField(slug_field="code", many=True, read_only=True)
    is_activable = serializers.BooleanField(read_only=True)

    class Meta:
        model = Module
        fields = ["code", "name", "tagline", "description", "category", "version", "icon", "status",
                  "is_activable", "requires"]
        read_only_fields = fields


class OrganizationModuleSerializer(ModuleSerializer):
    """Module vu depuis une organisation : droit (abonnement) et état d'activation."""

    is_entitled = serializers.SerializerMethodField()
    is_active = serializers.SerializerMethodField()

    class Meta(ModuleSerializer.Meta):
        fields = ModuleSerializer.Meta.fields + ["is_entitled", "is_active"]
        read_only_fields = fields

    def get_is_entitled(self, obj) -> bool:
        return obj.code in self.context["entitled"]

    def get_is_active(self, obj) -> bool:
        return obj.code in self.context["active"]
