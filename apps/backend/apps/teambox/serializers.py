from rest_framework import serializers

from apps.contacts.serializers import ContactSummarySerializer
from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictSerializer

from .models import Conversation, Message


class ConversationSerializer(serializers.ModelSerializer):
    contact = ContactSummarySerializer(read_only=True)
    assigned_to = UserPublicSerializer(read_only=True)

    class Meta:
        model = Conversation
        fields = ["id", "contact", "channel", "subject", "status", "assigned_to", "last_message_at",
                  "last_message_preview", "lead_reference", "closed_at", "created_at"]
        read_only_fields = fields


class ConversationCreateSerializer(StrictSerializer):
    contact_id = serializers.UUIDField()
    channel = serializers.ChoiceField(choices=Conversation.Channel.choices)
    subject = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    body = serializers.CharField(min_length=1, max_length=5000)
    direction = serializers.ChoiceField(choices=[Message.Direction.INBOUND, Message.Direction.OUTBOUND],
                                        default=Message.Direction.INBOUND)
    assign_to_me = serializers.BooleanField(default=True)


class ConversationUpdateSerializer(StrictSerializer):
    status = serializers.ChoiceField(choices=Conversation.Status.choices, required=False)
    subject = serializers.CharField(max_length=200, required=False, allow_blank=True)


class AssignSerializer(StrictSerializer):
    user_id = serializers.UUIDField(allow_null=True)


class MessageSerializer(serializers.ModelSerializer):
    author = UserPublicSerializer(read_only=True)

    class Meta:
        model = Message
        fields = ["id", "direction", "body", "author", "is_system", "delivery_status", "created_at"]
        read_only_fields = fields


class MessageCreateSerializer(StrictSerializer):
    direction = serializers.ChoiceField(choices=Message.Direction.choices, default=Message.Direction.OUTBOUND)
    body = serializers.CharField(min_length=1, max_length=5000)
