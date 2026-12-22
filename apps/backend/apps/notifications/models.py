"""Notifications internes destinées à un utilisateur (éventuellement dans le contexte d'une organisation)."""

from django.conf import settings
from django.db import models

from common.models import UUIDModel


class Notification(UUIDModel):
    class Type(models.TextChoices):
        INFO = "info"
        SUCCESS = "success"
        WARNING = "warning"
        SECURITY = "security"

    organization = models.ForeignKey("organizations.Organization", null=True, blank=True,
                                     on_delete=models.CASCADE, related_name="notifications")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField(max_length=200)
    message = models.TextField(max_length=2000)
    type = models.CharField(max_length=20, choices=Type.choices, default=Type.INFO)
    link = models.CharField(max_length=300, blank=True)  # chemin interne du frontend uniquement
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_read", "-created_at"])]
