"""
Réactions de BillFX aux événements de la plateforme — l'interconnexion de la suite.

BillFX n'importe aucun code de RelanceFX : il écoute ses événements. Toutes les références
reçues (contact, responsable) sont revérifiées dans l'organisation de l'événement.
"""

from apps.events.publisher import subscriber
from apps.modules_registry.services import usable_module_codes
from apps.organizations.models import Organization

from .services import draft_quote_from_lead


@subscriber("lead.converted")
def prepare_quote_for_won_lead(event):
    """Opportunité gagnée -> devis BROUILLON prêt à vérifier et envoyer (jamais envoyé automatiquement)."""
    if not event.organization_id:
        return
    organization = Organization.objects.filter(id=event.organization_id).first()
    if organization is None or "billfx" not in usable_module_codes(organization):
        return  # l'organisation n'utilise pas BillFX : rien à faire
    draft_quote_from_lead(organization, event.payload)  # idempotent
