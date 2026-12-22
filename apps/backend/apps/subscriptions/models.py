"""
Offres commerciales et abonnements ULB.

ATTENTION : SubscriptionInvoice concerne la facturation de ULB à ses clients.
Les factures que les entreprises émettent pour LEURS clients relèvent du module BillFX
(domaine séparé, tables séparées).
"""

from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel, UUIDModel
from common.validators import validate_currency_code


class Plan(TimeStampedModel):
    class Interval(models.TextChoices):
        MONTH = "month"
        YEAR = "year"

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    price = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, validators=[validate_currency_code])
    billing_interval = models.CharField(max_length=10, choices=Interval.choices, default=Interval.MONTH)
    trial_days = models.PositiveSmallIntegerField(default=0)
    # Limites globales, ex. {"max_users": 5}
    limits = models.JSONField(default=dict, blank=True)
    features = models.JSONField(default=list, blank=True)  # arguments commerciaux affichés
    is_active = models.BooleanField(default=True)
    is_public = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    modules = models.ManyToManyField("modules_registry.Module", through="PlanModule", related_name="plans")

    class Meta:
        db_table = "plans"
        ordering = ["sort_order", "price"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_free(self) -> bool:
        return self.price == 0


class PlanModule(UUIDModel):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="plan_modules")
    module = models.ForeignKey("modules_registry.Module", on_delete=models.CASCADE, related_name="plan_modules")
    configuration = models.JSONField(default=dict, blank=True)
    limits = models.JSONField(default=dict, blank=True)  # limites propres au module dans cette offre

    class Meta:
        db_table = "plan_modules"
        constraints = [models.UniqueConstraint(fields=["plan", "module"], name="uniq_plan_module")]


LIVE_STATUSES = ("trialing", "active", "past_due")


class Subscription(TimeStampedModel):
    class Status(models.TextChoices):
        TRIALING = "trialing"
        ACTIVE = "active"
        PAST_DUE = "past_due"
        CANCELLED = "cancelled"
        EXPIRED = "expired"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="subscriptions")
    plan = models.ForeignKey(Plan, on_delete=models.PROTECT, related_name="subscriptions")
    status = models.CharField(max_length=20, choices=Status.choices, db_index=True)
    starts_at = models.DateTimeField()
    current_period_start = models.DateTimeField()
    current_period_end = models.DateTimeField(null=True, blank=True)  # NULL = sans échéance (offre gratuite)
    trial_ends_at = models.DateTimeField(null=True, blank=True)
    cancel_at_period_end = models.BooleanField(default=False)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    external_reference = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "subscriptions"
        ordering = ["-created_at"]
        constraints = [
            # Une seule souscription vivante par organisation, garanti par la base.
            models.UniqueConstraint(fields=["organization"], condition=Q(status__in=LIVE_STATUSES),
                                    name="uniq_live_subscription_per_org"),
        ]


class SubscriptionInvoice(TimeStampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft"
        OPEN = "open"
        PAID = "paid"
        VOID = "void"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT,
                                     related_name="subscription_invoices")
    subscription = models.ForeignKey(Subscription, on_delete=models.PROTECT, related_name="invoices")
    invoice_number = models.CharField(max_length=50, unique=True)
    subtotal = models.DecimalField(max_digits=12, decimal_places=2)
    tax_amount = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, validators=[validate_currency_code])
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    due_date = models.DateField()
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "subscription_invoices"
        ordering = ["-created_at"]


class Payment(TimeStampedModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        SUCCEEDED = "succeeded"
        FAILED = "failed"
        REFUNDED = "refunded"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.PROTECT, related_name="payments")
    subscription_invoice = models.ForeignKey(SubscriptionInvoice, on_delete=models.PROTECT, related_name="payments")
    provider = models.CharField(max_length=50)
    provider_reference = models.CharField(max_length=200)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    currency = models.CharField(max_length=3, validators=[validate_currency_code])
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "payments"
        constraints = [
            # Idempotence : un même paiement fournisseur ne peut être enregistré deux fois.
            models.UniqueConstraint(fields=["provider", "provider_reference"], name="uniq_payment_provider_ref"),
        ]
