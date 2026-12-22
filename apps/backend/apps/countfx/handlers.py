"""
Réactions de CountFX aux événements de la plateforme — l'interconnexion de la suite.

CountFX n'importe aucun code de BillFX : il lit uniquement la charge utile des événements
(montants HT / TVA / TTC, date, moyen de paiement). Les écritures sont idempotentes et ne sont
passées que si CountFX est utilisable par l'organisation de l'événement.
"""

from apps.events.publisher import subscriber
from apps.modules_registry.services import usable_module_codes
from apps.organizations.models import Organization

from . import services


def _organization(event):
    if not event.organization_id:
        return None
    organization = Organization.objects.filter(id=event.organization_id).first()
    if organization is None or "countfx" not in usable_module_codes(organization):
        return None
    return organization


def _make_handler(event_type):
    def handler(event):
        organization = _organization(event)
        if organization is not None:
            services.post_from_billfx(organization, event_type, event.payload)

    handler.__name__ = f"post_{event_type.replace('.', '_')}"
    return subscriber(event_type)(handler)


for _event_type in services.BILLFX_EVENTS:
    _make_handler(_event_type)


@subscriber("module.activated")
def setup_and_catch_up(event):
    """Activation : plan comptable par défaut + rattrapage de l'historique BillFX déjà émis."""
    if event.payload.get("module") != "countfx":
        return
    organization = _organization(event)
    if organization is not None:
        services.ensure_setup(organization)
        services.import_billfx_history(organization)
