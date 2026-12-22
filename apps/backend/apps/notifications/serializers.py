from rest_framework import serializers

from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    organization_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "organization_id", "title", "message", "type", "link", "is_read", "created_at"]
        read_only_fields = fields
