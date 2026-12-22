"""
TeamBox — boîte de réception partagée : toutes les conversations client au même endroit.

V1 : les messages des canaux (WhatsApp, email, téléphone…) sont journalisés par l'équipe.
Les connecteurs officiels (WhatsApp Cloud API, email entrant) alimenteront ces mêmes
tables via le registre des intégrations ; `delivery_status` est prévu pour eux.
"""

from django.conf import settings
from django.db import models

from common.models import TimeStampedModel, UUIDModel


class Conversation(TimeStampedModel):
    class Channel(models.TextChoices):
        WHATSAPP = "whatsapp"
        EMAIL = "email"
        PHONE = "phone"
        SMS = "sms"
        WEBSITE = "website"
        FACEBOOK = "facebook"
        INSTAGRAM = "instagram"
        IN_PERSON = "in_person"
        OTHER = "other"

    class Status(models.TextChoices):
        OPEN = "open"
        PENDING = "pending"   # en attente du client
        CLOSED = "closed"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="teambox_conversations")
    contact = models.ForeignKey("contacts.Contact", on_delete=models.PROTECT, related_name="teambox_conversations")
    channel = models.CharField(max_length=20, choices=Channel.choices, default=Channel.WHATSAPP)
    subject = models.CharField(max_length=200, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OPEN, db_index=True)
    assigned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")
    last_message_at = models.DateTimeField(null=True, blank=True, db_index=True)
    last_message_preview = models.CharField(max_length=200, blank=True)
    # Opportunité RelanceFX née de cette conversation (référence opaque, pas de clé étrangère).
    lead_reference = models.UUIDField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        db_table = "teambox_conversations"
        ordering = ["-last_message_at"]
        indexes = [
            models.Index(fields=["organization", "status", "-last_message_at"]),
            models.Index(fields=["organization", "assigned_to"]),
        ]

    def __str__(self) -> str:
        return self.subject or f"Conversation {self.channel}"


class Message(UUIDModel):
    class Direction(models.TextChoices):
        INBOUND = "inbound"    # reçu du client
        OUTBOUND = "outbound"  # envoyé au client
        NOTE = "note"          # note interne, jamais visible du client

    class Delivery(models.TextChoices):
        LOGGED = "logged"  # journalisé manuellement (V1)
        SENT = "sent"
        DELIVERED = "delivered"
        FAILED = "failed"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="teambox_messages")
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    direction = models.CharField(max_length=10, choices=Direction.choices)
    body = models.TextField(max_length=5000)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                               related_name="+")
    is_system = models.BooleanField(default=False)
    delivery_status = models.CharField(max_length=10, choices=Delivery.choices, default=Delivery.LOGGED)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "teambox_messages"
        ordering = ["created_at"]
        indexes = [models.Index(fields=["conversation", "created_at"])]

    def __str__(self) -> str:
        return f"{self.direction}: {self.body[:40]}"
