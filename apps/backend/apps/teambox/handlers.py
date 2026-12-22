"""
Réactions de TeamBox aux événements RelanceFX — l'interconnexion de la suite.

TeamBox n'importe aucun code de RelanceFX : il écoute ses événements. La référence
de conversation transmise par RelanceFX est revérifiée ici comme appartenant à la
MÊME organisation que l'événement (sinon un id d'une autre entreprise pourrait
être lié par erreur ou malveillance).
"""

import uuid

from apps.events.publisher import subscriber

from .models import Conversation, Message


def _source_conversation(event):
    if event.payload.get("source") != "teambox" or not event.payload.get("source_reference"):
        return None
    try:
        conversation_id = uuid.UUID(event.payload["source_reference"])
    except ValueError:
        return None
    return Conversation.objects.filter(id=conversation_id, organization_id=event.organization_id).first()


def _system_note(conversation, body: str) -> None:
    Message.objects.create(organization_id=conversation.organization_id, conversation=conversation,
                           direction=Message.Direction.NOTE, body=body, is_system=True)


@subscriber("lead.created")
def link_conversation_to_lead(event):
    conversation = _source_conversation(event)
    if conversation is None or conversation.lead_reference:
        return  # idempotent : déjà lié
    conversation.lead_reference = uuid.UUID(event.payload["lead_id"])
    conversation.save(update_fields=["lead_reference", "updated_at"])
    _system_note(conversation, f"Opportunité « {event.payload.get('title', '')} » créée dans RelanceFX.")


@subscriber("lead.converted")
def announce_won_lead(event):
    conversation = _source_conversation(event)
    if conversation is not None:
        _system_note(conversation, "Opportunité gagnée dans RelanceFX. Bravo à l'équipe !")
