"""
Équipe ULB : comptes autorisés à utiliser la console d'administration de la plateforme.

Un accès n'est jamais supprimé, il est révoqué (`is_active=False`, `revoked_at`) :
l'historique « qui a eu accès, quand, accordé par qui » reste consultable.
Toute création / modification / révocation passe par apps.platform.services
et laisse une trace dans le journal d'audit.
"""

from django.conf import settings
from django.db import models

from common.models import TimeStampedModel

from . import catalog


class PlatformStaff(TimeStampedModel):
    class Role(models.TextChoices):
        OWNER = catalog.OWNER, catalog.ROLE_LABELS[catalog.OWNER]
        ADMIN = catalog.ADMIN, catalog.ROLE_LABELS[catalog.ADMIN]
        SUPPORT = catalog.SUPPORT, catalog.ROLE_LABELS[catalog.SUPPORT]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="platform_staff")
    role = models.CharField(max_length=20, choices=Role.choices)
    is_active = models.BooleanField(default=True, db_index=True)
    granted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "platform_staff"
        ordering = ["created_at"]
        verbose_name = "membre de l'équipe ULB"
        verbose_name_plural = "équipe ULB"

    def __str__(self) -> str:
        return f"{self.user} ({self.role})"

    @property
    def permissions(self) -> frozenset[str]:
        return catalog.permissions_for(self.role) if self.is_active else frozenset()

    @property
    def rank(self) -> int:
        return catalog.RANKS.get(self.role, 0)
