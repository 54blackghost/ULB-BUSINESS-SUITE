"""
Module Registry : catalogue des logiciels FX et leur activation par organisation.

Les modules sont administrés en base (et amorcés par `bootstrap_core`), jamais
dans une constante figée : on peut ajouter un module, le mettre en bêta ou le
retirer sans redéployer.
"""

from django.conf import settings
from django.db import models

from common.models import TimeStampedModel


class Module(TimeStampedModel):
    class Status(models.TextChoices):
        AVAILABLE = "available"
        BETA = "beta"
        COMING_SOON = "coming_soon"
        RETIRED = "retired"

    code = models.SlugField(max_length=50, unique=True)
    name = models.CharField(max_length=100)
    tagline = models.CharField(max_length=150, blank=True)
    description = models.TextField(blank=True)
    category = models.CharField(max_length=50, blank=True)
    version = models.CharField(max_length=20, default="0.1.0")
    icon = models.CharField(max_length=50, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.COMING_SOON)
    is_public = models.BooleanField(default=True)
    sort_order = models.PositiveSmallIntegerField(default=0)
    requires = models.ManyToManyField("self", symmetrical=False, blank=True, related_name="required_by")

    class Meta:
        db_table = "modules"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name

    @property
    def is_activable(self) -> bool:
        return self.is_public and self.status in (self.Status.AVAILABLE, self.Status.BETA)


class OrganizationModule(TimeStampedModel):
    class Status(models.TextChoices):
        ACTIVE = "active"
        INACTIVE = "inactive"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="organization_modules")
    module = models.ForeignKey(Module, on_delete=models.PROTECT, related_name="organization_modules")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE, db_index=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    activated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="+")
    deactivated_at = models.DateTimeField(null=True, blank=True)
    configuration = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "organization_modules"
        constraints = [models.UniqueConstraint(fields=["organization", "module"], name="uniq_org_module")]
