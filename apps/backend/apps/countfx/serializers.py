from decimal import Decimal

from rest_framework import serializers

from apps.identity.serializers import UserPublicSerializer
from common.serializers import StrictSerializer

from .models import Account, CountFXSettings, Entry, EntryLine, Journal, UnpostedEvent
from .services import MAX_LINES

_AMOUNT = {"max_digits": 16, "decimal_places": 2, "min_value": Decimal("0")}


class AccountSerializer(serializers.ModelSerializer):
    account_class = serializers.IntegerField(read_only=True)

    class Meta:
        model = Account
        fields = ["id", "code", "name", "account_class", "is_active", "is_system"]
        read_only_fields = fields


class AccountCreateSerializer(StrictSerializer):
    code = serializers.RegexField(r"^[1-9][0-9]{1,9}$")
    name = serializers.CharField(min_length=2, max_length=150)


class AccountUpdateSerializer(StrictSerializer):
    name = serializers.CharField(min_length=2, max_length=150, required=False)
    is_active = serializers.BooleanField(required=False)


class JournalSerializer(serializers.ModelSerializer):
    treasury_account = AccountSerializer(read_only=True)

    class Meta:
        model = Journal
        fields = ["id", "code", "name", "kind", "treasury_account", "is_system"]
        read_only_fields = fields


class SettingsSerializer(serializers.ModelSerializer):
    sales_account = AccountSerializer(read_only=True)

    class Meta:
        model = CountFXSettings
        fields = ["lock_date", "fiscal_year_start_month", "sales_account"]
        read_only_fields = fields


class SettingsWriteSerializer(StrictSerializer):
    lock_date = serializers.DateField(required=False, allow_null=True)
    fiscal_year_start_month = serializers.IntegerField(min_value=1, max_value=12, required=False)
    sales_account_id = serializers.UUIDField(required=False)


class EntryLineSerializer(serializers.ModelSerializer):
    account = AccountSerializer(read_only=True)

    class Meta:
        model = EntryLine
        fields = ["id", "position", "account", "label", "debit", "credit"]
        read_only_fields = fields


class _EntryRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Entry
        fields = ["id", "number", "date"]
        read_only_fields = fields


class EntrySummarySerializer(serializers.ModelSerializer):
    journal = serializers.SlugRelatedField(slug_field="code", read_only=True)

    class Meta:
        model = Entry
        fields = ["id", "journal", "number", "date", "label", "reference", "status", "source", "total", "created_at"]
        read_only_fields = fields


class EntrySerializer(EntrySummarySerializer):
    journal = JournalSerializer(read_only=True)
    lines = EntryLineSerializer(many=True, read_only=True)
    reversal_of = _EntryRefSerializer(read_only=True)
    reversed_by = serializers.SerializerMethodField()
    posted_by = UserPublicSerializer(read_only=True)
    created_by = UserPublicSerializer(read_only=True)
    is_balanced = serializers.SerializerMethodField()

    class Meta(EntrySummarySerializer.Meta):
        fields = EntrySummarySerializer.Meta.fields + [
            "lines", "source_type", "source_reference", "reversal_of", "reversed_by", "posted_at", "posted_by",
            "created_by", "is_balanced"]
        read_only_fields = fields

    def get_reversed_by(self, obj) -> dict | None:
        reversal = Entry.objects.filter(reversal_of=obj).only("id", "number", "date").first()
        return _EntryRefSerializer(reversal).data if reversal else None

    def get_is_balanced(self, obj) -> bool:
        lines = list(obj.lines.all())
        return len(lines) >= 2 and sum(x.debit for x in lines) == sum(x.credit for x in lines) > 0


class EntryLineInputSerializer(StrictSerializer):
    account_id = serializers.UUIDField()
    label = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    debit = serializers.DecimalField(required=False, default=Decimal("0"), **_AMOUNT)
    credit = serializers.DecimalField(required=False, default=Decimal("0"), **_AMOUNT)


class EntryCreateSerializer(StrictSerializer):
    journal_id = serializers.UUIDField()
    date = serializers.DateField()
    label = serializers.CharField(min_length=2, max_length=200)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    lines = EntryLineInputSerializer(many=True, min_length=1, max_length=MAX_LINES)


class EntryUpdateSerializer(StrictSerializer):
    journal_id = serializers.UUIDField(required=False)
    date = serializers.DateField(required=False)
    label = serializers.CharField(min_length=2, max_length=200, required=False)
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True)
    lines = EntryLineInputSerializer(many=True, required=False, min_length=1, max_length=MAX_LINES)


class ReverseSerializer(StrictSerializer):
    date = serializers.DateField()


class ExpenseSerializer(StrictSerializer):
    date = serializers.DateField()
    label = serializers.CharField(min_length=2, max_length=150)
    supplier = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")
    account_id = serializers.UUIDField()
    amount = serializers.DecimalField(max_digits=16, decimal_places=2, min_value=Decimal("0.01"))
    tax_amount = serializers.DecimalField(required=False, default=Decimal("0"), **_AMOUNT)
    payment_method = serializers.ChoiceField(choices=["cash", "mobile_money", "bank_transfer", "card", "cheque",
                                                      "unpaid"])
    reference = serializers.CharField(max_length=100, required=False, allow_blank=True, default="")


class UnpostedEventSerializer(serializers.ModelSerializer):
    summary = serializers.SerializerMethodField()

    class Meta:
        model = UnpostedEvent
        fields = ["id", "event_type", "source_reference", "reason", "summary", "created_at"]
        read_only_fields = fields

    def get_summary(self, obj) -> dict:
        # Uniquement les champs utiles à l'affichage (pas de recopie brute de la charge utile).
        p = obj.payload or {}
        return {k: p.get(k) for k in ("number", "invoice_number", "customer_name", "total", "amount", "currency",
                                      "issue_date", "paid_on", "method") if p.get(k) is not None}
