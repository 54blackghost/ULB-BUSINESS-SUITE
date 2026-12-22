"""
Organisations (tenants), adhésions et invitations.

L'Organization est la frontière d'isolation des données : toute donnée métier
appartenant à une entreprise porte une clé `organization` et n'est accessible
qu'à travers une adhésion active (voir apps.access.permissions).
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel, UUIDModel
from common.validators import validate_country_code, validate_currency_code, validate_timezone


class Organization(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        SUSPENDED = "suspended"      # par ULB (impayé, abus…)
        DEACTIVATED = "deactivated"  # par le client (suppression contrôlée)

    name = models.CharField(max_length=150)
    slug = models.SlugField(max_length=80, unique=True)
    legal_name = models.CharField(max_length=200, blank=True)
    logo_url = models.URLField(max_length=2048, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    country_code = models.CharField(max_length=2, validators=[validate_country_code])
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField(max_length=500, blank=True)
    default_currency = models.CharField(max_length=3, default="XOF", validators=[validate_currency_code])
    timezone = models.CharField(max_length=64, default="Africa/Abidjan", validators=[validate_timezone])
    sector = models.CharField(max_length=100, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    # Exige un second facteur vérifié (2FA) de chaque membre pour accéder aux données.
    require_mfa = models.BooleanField(default=False)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    deactivated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "organizations"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Membership(UUIDModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        SUSPENDED = "suspended"
        REMOVED = "removed"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships")
    role = models.ForeignKey("access.Role", on_delete=models.PROTECT, related_name="memberships")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    joined_at = models.DateTimeField(auto_now_add=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "memberships"
        ordering = ["joined_at"]
        constraints = [models.UniqueConstraint(fields=["organization", "user"], name="uniq_membership_org_user")]


class Invitation(UUIDModel):
    class Status(models.TextChoices):
        PENDING = "pending"
        ACCEPTED = "accepted"
        REVOKED = "revoked"
        EXPIRED = "expired"

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.ForeignKey("access.Role", on_delete=models.PROTECT, related_name="invitations")
    # SHA-256 du token : le token brut n'existe que dans l'email envoyé à l'invité.
    token_hash = models.CharField(max_length=64, unique=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, db_index=True)
    expires_at = models.DateTimeField()
    invited_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    accepted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    accepted_at = models.DateTimeField(null=True, blank=True)
    send_count = models.PositiveSmallIntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "invitations"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "email"], condition=Q(status="pending"),
                                    name="uniq_pending_invitation_per_email"),
        ]
