import re

from rest_framework import serializers

from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictModelSerializer

from .models import Contact

_PHONE_RE = re.compile(r"^\+?[0-9 ().-]{6,30}$")
_TAG_RE = re.compile(r"^[\w\- ]{1,30}$")

CONTACT_FIELDS = ["kind", "first_name", "last_name", "company_name", "job_title", "email", "phone", "whatsapp",
                  "country_code", "city", "address", "source", "tags", "notes", "marketing_consent"]


class ContactSummarySerializer(serializers.ModelSerializer):
    """Vue courte, embarquée dans les opportunités et conversations."""

    display_name = serializers.CharField(read_only=True)

    class Meta:
        model = Contact
        fields = ["id", "display_name", "kind", "company_name", "email", "phone", "whatsapp", "is_archived"]
        read_only_fields = fields


class ContactSerializer(serializers.ModelSerializer):
    display_name = serializers.CharField(read_only=True)
    owner = UserPublicSerializer(read_only=True)

    class Meta:
        model = Contact
        fields = ["id", "display_name", *CONTACT_FIELDS, "owner", "marketing_consent_at", "is_archived",
                  "created_at", "updated_at"]
        read_only_fields = fields


class ContactWriteSerializer(StrictModelSerializer):
    owner_id = serializers.UUIDField(required=False, allow_null=True)

    class Meta:
        model = Contact
        fields = [*CONTACT_FIELDS, "owner_id"]

    def validate_phone(self, value):
        if value and not _PHONE_RE.match(value):
            raise serializers.ValidationError("Numéro de téléphone invalide.")
        return value

    validate_whatsapp = validate_phone

    def validate_country_code(self, value):
        return value.upper()

    def validate_email(self, value):
        return value.lower()

    def validate_tags(self, value):
        if not isinstance(value, list) or len(value) > 20:
            raise serializers.ValidationError("20 étiquettes maximum.")
        cleaned = []
        for tag in value:
            if not isinstance(tag, str) or not _TAG_RE.match(tag.strip()):
                raise serializers.ValidationError("Étiquette invalide (30 caractères, lettres et chiffres).")
            if tag.strip() not in cleaned:
                cleaned.append(tag.strip())
        return cleaned
