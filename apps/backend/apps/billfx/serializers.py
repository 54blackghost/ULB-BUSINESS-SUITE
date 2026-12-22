"""
Sérialiseurs BillFX.

Les sérialiseurs d'écriture sont stricts (champ inconnu => 400) et n'exposent AUCUN champ de
montant calculé, de statut, de numéro ou d'organisation : ces valeurs viennent du serveur seul.
"""

from decimal import Decimal

from rest_framework import serializers

from apps.contacts.serializers import ContactSummarySerializer
from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictSerializer

from . import money, services
from .models import BillingSettings, Document, DocumentLine, Payment, Product

_PREFIX = r"^[A-Z0-9]{1,10}$"
_PERCENT = {"max_digits": 5, "decimal_places": 2, "min_value": Decimal("0"), "max_value": Decimal("100")}
_PRICE = {"max_digits": 14, "decimal_places": 2, "min_value": Decimal("0")}


# ------------------------------------------------------------------ Paramètres
class BillingSettingsSerializer(serializers.ModelSerializer):
    class Meta:
        model = BillingSettings
        fields = ["quote_prefix", "invoice_prefix", "credit_note_prefix", "default_tax_rate", "payment_terms_days",
                  "quote_validity_days", "company_registration", "company_tax_id", "bank_details", "default_notes",
                  "default_terms", "footer"]
        read_only_fields = fields


class BillingSettingsWriteSerializer(StrictSerializer):
    quote_prefix = serializers.RegexField(_PREFIX, required=False)
    invoice_prefix = serializers.RegexField(_PREFIX, required=False)
    credit_note_prefix = serializers.RegexField(_PREFIX, required=False)
    default_tax_rate = serializers.DecimalField(required=False, **_PERCENT)
    payment_terms_days = serializers.IntegerField(min_value=0, max_value=365, required=False)
    quote_validity_days = serializers.IntegerField(min_value=1, max_value=365, required=False)
    company_registration = serializers.CharField(max_length=100, required=False, allow_blank=True)
    company_tax_id = serializers.CharField(max_length=100, required=False, allow_blank=True)
    bank_details = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    default_notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    default_terms = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    footer = serializers.CharField(max_length=300, required=False, allow_blank=True)

    def validate(self, attrs):
        prefixes = [attrs.get(k) for k in ("quote_prefix", "invoice_prefix", "credit_note_prefix") if attrs.get(k)]
        if len(prefixes) != len(set(prefixes)):
            raise serializers.ValidationError("Chaque type de document doit avoir un préfixe différent.")
        return attrs


# ------------------------------------------------------------------ Catalogue
class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "name", "description", "unit", "unit_price", "tax_rate", "is_archived", "created_at"]
        read_only_fields = fields


class ProductWriteSerializer(StrictSerializer):
    name = serializers.CharField(min_length=1, max_length=200)
    description = serializers.CharField(max_length=1000, required=False, allow_blank=True)
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True)
    unit_price = serializers.DecimalField(**_PRICE)
    tax_rate = serializers.DecimalField(required=False, **_PERCENT)
    is_archived = serializers.BooleanField(required=False)


# ------------------------------------------------------------------ Documents
class DocumentLineSerializer(serializers.ModelSerializer):
    product_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = DocumentLine
        fields = ["id", "position", "product_id", "description", "quantity", "unit", "unit_price",
                  "discount_percent", "tax_rate", "subtotal", "tax_amount", "total"]
        read_only_fields = fields


class LineInputSerializer(StrictSerializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True)
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3, min_value=Decimal("0.001"),
                                        max_value=Decimal("1000000"))
    unit = serializers.CharField(max_length=20, required=False, allow_blank=True)
    unit_price = serializers.DecimalField(required=False, allow_null=True, **_PRICE)
    discount_percent = serializers.DecimalField(required=False, **_PERCENT)
    tax_rate = serializers.DecimalField(required=False, allow_null=True, **_PERCENT)


class _RelatedSerializer(serializers.ModelSerializer):
    class Meta:
        model = Document
        fields = ["id", "kind", "number", "status"]
        read_only_fields = fields


class DocumentSummarySerializer(serializers.ModelSerializer):
    """Vue de liste (sans lignes)."""

    contact = ContactSummarySerializer(read_only=True)
    owner = UserPublicSerializer(read_only=True)
    balance_due = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True)
    is_overdue = serializers.SerializerMethodField()
    is_expired = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = ["id", "kind", "status", "number", "contact", "currency", "issue_date", "due_date", "valid_until",
                  "subtotal", "tax_total", "total", "amount_paid", "balance_due", "is_overdue", "is_expired",
                  "source", "source_reference", "owner", "created_at", "updated_at"]
        read_only_fields = fields

    def _today(self, obj):
        cache = self.context.setdefault("_today", {})
        if obj.organization_id not in cache:
            cache[obj.organization_id] = services.today_for(obj.organization)
        return cache[obj.organization_id]

    def get_is_overdue(self, obj) -> bool:
        return (obj.kind == Document.Kind.INVOICE and obj.status in services.OPEN_INVOICE_STATUSES
                and obj.due_date is not None and obj.due_date < self._today(obj))

    def get_is_expired(self, obj) -> bool:
        return (obj.kind == Document.Kind.QUOTE and obj.status == Document.Status.SENT
                and obj.valid_until is not None and obj.valid_until < self._today(obj))


class DocumentSerializer(DocumentSummarySerializer):
    """Vue détaillée : lignes, récapitulatif des taxes, coordonnées, documents liés."""

    lines = DocumentLineSerializer(many=True, read_only=True)
    tax_breakdown = serializers.SerializerMethodField()
    customer = serializers.SerializerMethodField()
    seller = serializers.SerializerMethodField()
    related_document = _RelatedSerializer(read_only=True)
    derived_documents = _RelatedSerializer(many=True, read_only=True)

    class Meta(DocumentSummarySerializer.Meta):
        fields = DocumentSummarySerializer.Meta.fields + [
            "lines", "tax_breakdown", "customer", "seller", "notes", "terms", "related_document",
            "derived_documents", "sent_at", "accepted_at", "declined_at", "issued_at", "paid_at", "cancelled_at",
            "cancel_reason"]
        read_only_fields = fields

    def get_tax_breakdown(self, obj) -> list:
        return money.tax_breakdown(obj.lines.all())

    def get_customer(self, obj) -> dict:
        # Un brouillon reflète les données actuelles ; un document envoyé/émis garde son instantané.
        if obj.status == Document.Status.DRAFT or not obj.customer_snapshot:
            return services.customer_snapshot(obj.contact)
        return obj.customer_snapshot

    def get_seller(self, obj) -> dict:
        if obj.status == Document.Status.DRAFT or not obj.seller_snapshot:
            return services.seller_snapshot(obj.organization, services.get_settings(obj.organization))
        return obj.seller_snapshot


class DocumentCreateSerializer(StrictSerializer):
    kind = serializers.ChoiceField(choices=[Document.Kind.QUOTE, Document.Kind.INVOICE])
    contact_id = serializers.UUIDField()
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)
    issue_date = serializers.DateField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    valid_until = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    terms = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    owner_id = serializers.UUIDField(required=False)
    source_reference = serializers.UUIDField(required=False, allow_null=True)
    lines = LineInputSerializer(many=True, min_length=1, max_length=services.MAX_LINES)


class DocumentUpdateSerializer(StrictSerializer):
    contact_id = serializers.UUIDField(required=False)
    currency = serializers.RegexField(r"^[A-Z]{3}$", required=False)
    issue_date = serializers.DateField(required=False, allow_null=True)
    due_date = serializers.DateField(required=False, allow_null=True)
    valid_until = serializers.DateField(required=False, allow_null=True)
    notes = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    terms = serializers.CharField(max_length=2000, required=False, allow_blank=True)
    owner_id = serializers.UUIDField(required=False)
    lines = LineInputSerializer(many=True, required=False, min_length=1, max_length=services.MAX_LINES)


class CancelReasonSerializer(StrictSerializer):
    reason = serializers.CharField(min_length=3, max_length=300)


# ------------------------------------------------------------------ Paiements
class PaymentSerializer(serializers.ModelSerializer):
    recorded_by = UserPublicSerializer(read_only=True)
    invoice = serializers.SerializerMethodField()

    class Meta:
        model = Payment
        fields = ["id", "invoice", "amount", "method", "paid_on", "reference", "notes", "recorded_by", "created_at",
                  "voided_at", "void_reason"]
        read_only_fields = fields

    def get_invoice(self, obj) -> dict:
        return {"id": str(obj.invoice_id), "number": obj.invoice.number, "currency": obj.invoice.currency,
                "contact_name": obj.invoice.contact.display_name}


class PaymentCreateSerializer(StrictSerializer):
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.01"))
    method = serializers.ChoiceField(choices=Payment.Method.choices)
    paid_on = serializers.DateField()
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
