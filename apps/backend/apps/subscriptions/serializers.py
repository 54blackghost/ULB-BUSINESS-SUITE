from rest_framework import serializers

from common.serializers import StrictSerializer

from .models import Plan, Subscription, SubscriptionInvoice


class PlanSerializer(serializers.ModelSerializer):
    modules = serializers.SlugRelatedField(slug_field="code", many=True, read_only=True)

    class Meta:
        model = Plan
        fields = ["code", "name", "description", "price", "currency", "billing_interval", "trial_days", "limits",
                  "features", "modules"]
        read_only_fields = fields


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = PlanSerializer(read_only=True)

    class Meta:
        model = Subscription
        fields = ["id", "plan", "status", "starts_at", "current_period_start", "current_period_end", "trial_ends_at",
                  "cancel_at_period_end", "cancelled_at"]
        read_only_fields = fields


class CheckoutSerializer(StrictSerializer):
    plan_code = serializers.SlugField(max_length=50)


class SubscriptionInvoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionInvoice
        fields = ["id", "invoice_number", "subtotal", "tax_amount", "total", "currency", "status", "due_date",
                  "issued_at"]
        read_only_fields = fields
