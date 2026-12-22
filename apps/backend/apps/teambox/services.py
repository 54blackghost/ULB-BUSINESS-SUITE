"""
Services TeamBox.

Visibilité :
- `teambox.view_all` : toutes les conversations ;
- sinon : les conversations qui me sont assignées + celles non assignées (file commune),
  pour que tout agent puisse prendre en charge un nouveau client.
"""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.access.permissions import has_perm
from apps.contacts.services import get_contact
from apps.events.publisher import publish
from apps.notifications.services import notify
from apps.organizations.services import resolve_assignee
from common.exceptions import ForbiddenError, NotFoundError

from .models import Conversation, Message


def visible_conversations(membership):
    qs = Conversation.objects.filter(organization=membership.organization).select_related("contact", "assigned_to")
    if not has_perm(membership, "teambox.view_all"):
        qs = qs.filter(Q(assigned_to=membership.user) | Q(assigned_to__isnull=True))
    return qs


def get_conversation(membership, conversation_id) -> Conversation:
    conversation = visible_conversations(membership).filter(id=conversation_id).first()
    if conversation is None:
        raise NotFoundError("Conversation introuvable.", code="conversation_not_found")
    return conversation


def _append(conversation: Conversation, *, direction: str, body: str, author=None, is_system=False) -> Message:
    message = Message.objects.create(organization_id=conversation.organization_id, conversation=conversation,
                                     direction=direction, body=body, author=author, is_system=is_system)
    if direction != Message.Direction.NOTE:
        conversation.last_message_at = message.created_at
        conversation.last_message_preview = body[:200]
    conversation.save()
    return message


@transaction.atomic
def create_conversation(membership, data: dict) -> tuple[Conversation, Message]:
    org = membership.organization
    contact = get_contact(org, data["contact_id"])
    conversation = Conversation.objects.create(
        organization=org, contact=contact, channel=data["channel"], subject=data.get("subject", ""),
        assigned_to=membership.user if data.get("assign_to_me", True) else None, created_by=membership.user,
        last_message_at=timezone.now())
    message = _append(conversation, direction=data.get("direction", Message.Direction.INBOUND),
                      body=data["body"], author=membership.user)
    if message.direction == Message.Direction.INBOUND:
        _publish_received(conversation, message)
    return conversation, message


def _publish_received(conversation: Conversation, message: Message) -> None:
    publish("conversation.received", {"conversation_id": str(conversation.id), "message_id": str(message.id),
                                      "contact_id": str(conversation.contact_id), "channel": conversation.channel},
            organization_id=conversation.organization_id)


@transaction.atomic
def post_message(membership, conversation: Conversation, *, direction: str, body: str) -> Message:
    if direction == Message.Direction.INBOUND and conversation.status == Conversation.Status.CLOSED:
        conversation.status = Conversation.Status.OPEN  # le client relance : on rouvre
        conversation.closed_at = None
    if direction == Message.Direction.OUTBOUND and conversation.assigned_to_id is None:
        conversation.assigned_to = membership.user  # répondre = prendre en charge
    message = _append(conversation, direction=direction, body=body, author=membership.user)
    if direction == Message.Direction.INBOUND:
        _publish_received(conversation, message)
    elif direction == Message.Direction.OUTBOUND:
        publish("message.sent", {"conversation_id": str(conversation.id), "message_id": str(message.id),
                                 "channel": conversation.channel}, organization_id=conversation.organization_id)
    return message


@transaction.atomic
def assign(membership, conversation: Conversation, user_id) -> Conversation:
    is_self = user_id is not None and str(user_id) == str(membership.user.id)
    releasing_self = user_id is None and conversation.assigned_to_id == membership.user.id
    if not (is_self or releasing_self) and not has_perm(membership, "teambox.assign"):
        raise ForbiddenError("Vous ne pouvez assigner une conversation qu'à vous-même.", code="assign_forbidden")

    assignee = resolve_assignee(conversation.organization, user_id, permission="teambox.view") if user_id else None
    conversation.assigned_to = assignee
    conversation.save(update_fields=["assigned_to", "updated_at"])
    who = (assignee.full_name or assignee.email) if assignee else "personne"
    _append(conversation, direction=Message.Direction.NOTE, is_system=True, author=membership.user,
            body=f"Conversation assignée à {who}.")
    if assignee and assignee.id != membership.user.id:
        notify(assignee, "Conversation assignée", f"{conversation.contact.display_name} — {conversation.channel}",
               organization=conversation.organization, link=f"/apps/teambox/{conversation.id}")
    return conversation


@transaction.atomic
def update_conversation(membership, conversation: Conversation, data: dict) -> Conversation:
    if "status" in data and data["status"] != conversation.status:
        conversation.status = data["status"]
        conversation.closed_at = timezone.now() if data["status"] == Conversation.Status.CLOSED else None
        labels = {"open": "rouverte", "pending": "mise en attente", "closed": "clôturée"}
        _append(conversation, direction=Message.Direction.NOTE, is_system=True, author=membership.user,
                body=f"Conversation {labels[data['status']]}.")
        if data["status"] == Conversation.Status.CLOSED:
            publish("conversation.closed", {"conversation_id": str(conversation.id)},
                    organization_id=conversation.organization_id)
    if "subject" in data:
        conversation.subject = data["subject"]
    conversation.save()
    return conversation


def stats(membership) -> dict:
    base = visible_conversations(membership).exclude(status=Conversation.Status.CLOSED)
    return {
        "open": base.filter(status=Conversation.Status.OPEN).count(),
        "pending": base.filter(status=Conversation.Status.PENDING).count(),
        "unassigned": base.filter(assigned_to__isnull=True).count(),
        "mine": base.filter(assigned_to=membership.user).count(),
    }
