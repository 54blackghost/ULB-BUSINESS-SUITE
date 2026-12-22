"""
Bus d'événements interne fiable.

- OutboxEvent : pattern Transactional Outbox. L'événement est écrit dans la MÊME
  transaction que la donnée métier. Si la transaction échoue, l'événement n'existe
  pas ; si elle réussit, il sera forcément traité (au moins une fois).
- ProcessedWebhook : pattern Inbox. Mémorise les webhooks déjà reçus pour garantir
  l'idempotence face aux renvois des fournisseurs.
"""

import uuid

from django.db import models


class OutboxEvent(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending"
        DONE = "done"
        FAILED = "failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    event_type = models.CharField(max_length=100, db_index=True)
    # Pas de clé étrangère : le bus reste découplé des domaines (et survit aux suppressions).
    organization_id = models.UUIDField(null=True, blank=True, db_index=True)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    attempts = models.PositiveIntegerField(default=0)
    available_at = models.DateTimeField(db_index=True)
    processed_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "outbox_events"
        ordering = ["created_at"]
        indexes = [models.Index(fields=["status", "available_at"])]

    def __str__(self) -> str:
        return f"{self.event_type} ({self.status})"


class ProcessedWebhook(models.Model):
    id = models.BigAutoField(primary_key=True)
    provider = models.CharField(max_length=50)
    event_id = models.CharField(max_length=128)
    event_type = models.CharField(max_length=100, blank=True)
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "processed_webhooks"
        constraints = [models.UniqueConstraint(fields=["provider", "event_id"], name="uniq_webhook_provider_event")]

    def __str__(self) -> str:
        return f"{self.provider}:{self.event_id}"
