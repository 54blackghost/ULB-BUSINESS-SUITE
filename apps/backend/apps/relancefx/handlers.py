"""Réactions de RelanceFX aux événements de la plateforme."""

from apps.events.publisher import subscriber
from apps.organizations.models import Organization

from .services import ensure_default_stages


@subscriber("module.activated")
def create_default_pipeline(event):
    if event.payload.get("module") == "relancefx" and event.organization_id:
        org = Organization.objects.filter(id=event.organization_id).first()
        if org:
            ensure_default_stages(org)  # idempotent
