"""
RelanceFX — CRM : pipeline commercial, opportunités, relances.

Toutes les tables portent `organization` (isolation multi-tenant) et référencent
le répertoire partagé `contacts.Contact`.
"""

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models

from common.models import TimeStampedModel, UUIDModel
from common.validators import validate_currency_code


class PipelineStage(UUIDModel):
    class Kind(models.TextChoices):
        OPEN = "open"
        WON = "won"
        LOST = "lost"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="relancefx_stages")
    name = models.CharField(max_length=60)
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.OPEN)
    position = models.PositiveSmallIntegerField(default=0)
    probability = models.PositiveSmallIntegerField(default=10, validators=[MaxValueValidator(100)])
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "relancefx_stages"
        ordering = ["position", "created_at"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_stage_name_per_org")]

    def __str__(self) -> str:
        return self.name


class Lead(TimeStampedModel):
    """Opportunité commerciale : un contact, un besoin, une valeur, une étape."""

    class Status(models.TextChoices):
        OPEN = "open"
        WON = "won"
        LOST = "lost"

    class Source(models.TextChoices):
        MANUAL = "manual"
        TEAMBOX = "teambox"
        WEBSITE = "website"
        REFERRAL = "referral"
        ADS = "ads"
        CAMPAIGN = "campaign"
        OTHER = "other"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="relancefx_leads")
    contact = models.ForeignKey("contacts.Contact", on_delete=models.PROTECT, related_name="relancefx_leads")
    title = models.CharField(max_length=200)
    stage = models.ForeignKey(PipelineStage, on_delete=models.PROTECT, related_name="leads")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    currency = models.CharField(max_length=3, validators=[validate_currency_code])
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    # Référence opaque vers l'objet d'origine dans un autre logiciel (ex. conversation TeamBox).
    # Pas de clé étrangère : les logiciels restent découplés.
    source_reference = models.UUIDField(null=True, blank=True, db_index=True)
    expected_close_date = models.DateField(null=True, blank=True)
    won_at = models.DateTimeField(null=True, blank=True)
    lost_at = models.DateTimeField(null=True, blank=True)
    lost_reason = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "relancefx_leads"
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["organization", "status", "-updated_at"]),
            models.Index(fields=["organization", "owner"]),
        ]

    def __str__(self) -> str:
        return self.title


class FollowUp(UUIDModel):
    """Relance planifiée : appeler, écrire, rencontrer… à une date donnée."""

    class Kind(models.TextChoices):
        CALL = "call"
        EMAIL = "email"
        WHATSAPP = "whatsapp"
        MEETING = "meeting"
        TASK = "task"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="relancefx_followups")
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="followups")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CALL)
    title = models.CharField(max_length=200)
    due_at = models.DateTimeField()
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    notes = models.TextField(max_length=2000, blank=True)
    done_at = models.DateTimeField(null=True, blank=True)
    done_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "relancefx_followups"
        ordering = ["due_at"]
        indexes = [models.Index(fields=["organization", "assigned_to", "done_at", "due_at"])]

    def __str__(self) -> str:
        return self.title


class LeadActivity(UUIDModel):
    """Fil d'historique d'une opportunité (notes et événements automatiques). En ajout seul."""

    class Kind(models.TextChoices):
        CREATED = "created"
        NOTE = "note"
        STAGE_CHANGED = "stage_changed"
        WON = "won"
        LOST = "lost"
        ASSIGNED = "assigned"
        FOLLOWUP_DONE = "followup_done"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="relancefx_activities")
    lead = models.ForeignKey(Lead, on_delete=models.CASCADE, related_name="activities")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    body = models.TextField(max_length=5000, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "relancefx_activities"
        ordering = ["-created_at"]
