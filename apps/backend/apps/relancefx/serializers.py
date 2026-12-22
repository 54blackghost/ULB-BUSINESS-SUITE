from rest_framework import serializers

from apps.contacts.serializers import ContactSummarySerializer
from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictSerializer

from .models import FollowUp, Lead, LeadActivity, PipelineStage


class StageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PipelineStage
        fields = ["id", "name", "kind", "position", "probability"]
        read_only_fields = fields


class StageWriteSerializer(StrictSerializer):
    name = serializers.CharField(min_length=1, max_length=60)
    kind = serializers.ChoiceField(choices=PipelineStage.Kind.choices, default=PipelineStage.Kind.OPEN)
    probability = serializers.IntegerField(min_value=0, max_value=100, default=10)


class StageOrderSerializer(StrictSerializer):
    stage_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=20)


class LeadSerializer(serializers.ModelSerializer):
    contact = ContactSummarySerializer(read_only=True)
    stage = StageSerializer(read_only=True)
    owner = UserPublicSerializer(read_only=True)

    class Meta:
        model = Lead
        fields = ["id", "title", "contact", "stage", "status", "value", "currency", "owner", "source",
                  "source_reference", "expected_close_date", "won_at", "lost_at", "lost_reason", "created_at",
                  "updated_at"]
        read_only_fields = fields


class LeadCreateSerializer(StrictSerializer):
    contact_id = serializers.UUIDField()
    title = serializers.CharField(min_length=2, max_length=200)
    stage_id = serializers.UUIDField(required=False)
    value = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, required=False)
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)
    owner_id = serializers.UUIDField(required=False)
    source = serializers.ChoiceField(choices=Lead.Source.choices, required=False)
    source_reference = serializers.UUIDField(required=False, allow_null=True)
    expected_close_date = serializers.DateField(required=False, allow_null=True)


class LeadUpdateSerializer(StrictSerializer):
    contact_id = serializers.UUIDField(required=False)
    title = serializers.CharField(min_length=2, max_length=200, required=False)
    value = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, required=False)
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)
    owner_id = serializers.UUIDField(required=False)
    expected_close_date = serializers.DateField(required=False, allow_null=True)


class LeadMoveSerializer(StrictSerializer):
    stage_id = serializers.UUIDField()
    lost_reason = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")


class ActivitySerializer(serializers.ModelSerializer):
    author = UserPublicSerializer(read_only=True)

    class Meta:
        model = LeadActivity
        fields = ["id", "kind", "body", "metadata", "author", "created_at"]
        read_only_fields = fields


class NoteSerializer(StrictSerializer):
    body = serializers.CharField(min_length=1, max_length=5000)


class FollowUpSerializer(serializers.ModelSerializer):
    assigned_to = UserPublicSerializer(read_only=True)
    lead = serializers.SerializerMethodField()

    class Meta:
        model = FollowUp
        fields = ["id", "lead", "kind", "title", "due_at", "assigned_to", "notes", "done_at", "created_at"]
        read_only_fields = fields

    def get_lead(self, obj) -> dict:
        return {"id": str(obj.lead_id), "title": obj.lead.title, "contact_name": obj.lead.contact.display_name}


class FollowUpWriteSerializer(StrictSerializer):
    kind = serializers.ChoiceField(choices=FollowUp.Kind.choices, default=FollowUp.Kind.CALL)
    title = serializers.CharField(min_length=2, max_length=200)
    due_at = serializers.DateTimeField()
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True, default="")
    assigned_to_id = serializers.UUIDField(required=False)


class FollowUpCompleteSerializer(StrictSerializer):
    notes = serializers.CharField(max_length=1000, required=False, allow_blank=True, default="")
