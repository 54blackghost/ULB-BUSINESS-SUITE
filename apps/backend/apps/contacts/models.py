"""
Répertoire de contacts partagé par tous les logiciels FX.

C'est la pièce qui réalise la promesse de la suite : un prospect créé dans RelanceFX
est le même contact qu'un interlocuteur TeamBox, et sera le client facturé par BillFX.
Chaque logiciel référence `Contact` au lieu de dupliquer les coordonnées.
"""

from django.conf import settings
from django.db import models

from common.models import TimeStampedModel
from common.validators import validate_country_code


class Contact(TimeStampedModel):
    class Kind(models.TextChoices):
        PERSON = "person"
        COMPANY = "company"

    class Source(models.TextChoices):
        MANUAL = "manual"
        TEAMBOX = "teambox"
        RELANCEFX = "relancefx"
        WEBSITE = "website"
        REFERRAL = "referral"
        ADS = "ads"
        IMPORT = "import"
        OTHER = "other"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="contacts")
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.PERSON)
    first_name = models.CharField(max_length=100, blank=True)
    last_name = models.CharField(max_length=100, blank=True)
    company_name = models.CharField(max_length=200, blank=True)
    job_title = models.CharField(max_length=100, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=30, blank=True)
    whatsapp = models.CharField(max_length=30, blank=True)
    country_code = models.CharField(max_length=2, blank=True, validators=[validate_country_code])
    city = models.CharField(max_length=100, blank=True)
    address = models.TextField(max_length=500, blank=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    tags = models.JSONField(default=list, blank=True)
    notes = models.TextField(max_length=5000, blank=True)
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    # Consentement marketing (prérequis de toute campagne SendFX)
    marketing_consent = models.BooleanField(default=False)
    marketing_consent_at = models.DateTimeField(null=True, blank=True)
    is_archived = models.BooleanField(default=False, db_index=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "contacts"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["organization", "-created_at"]),
            models.Index(fields=["organization", "email"]),
            models.Index(fields=["organization", "phone"]),
        ]

    def __str__(self) -> str:
        return self.display_name

    @property
    def display_name(self) -> str:
        person = f"{self.first_name} {self.last_name}".strip()
        if self.kind == self.Kind.COMPANY:
            return self.company_name or person or self.email or "Sans nom"
        return person or self.company_name or self.email or self.phone or "Sans nom"
