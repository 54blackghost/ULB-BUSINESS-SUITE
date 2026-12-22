"""
Réactions de ScreenTimeFX aux événements de la plateforme.

`member.removed` : la personne quitte l'organisation. Elle est retirée des projets, ses tâches
ouvertes redeviennent « non attribuées » (pour que rien ne reste bloqué) et son minuteur éventuel
est abandonné. Ses temps passés sont conservés. Handler idempotent.
"""

from apps.events.publisher import subscriber
from apps.organizations.models import Membership

from . import services


@subscriber("member.removed")
def forget_removed_member(event):
    membership_id = (event.payload or {}).get("membership_id")
    if not membership_id or not event.organization_id:
        return
    membership = (Membership.objects.select_related("organization")
                  .filter(id=membership_id, organization_id=event.organization_id).first())
    # Revérification : l'adhésion doit appartenir à l'organisation de l'événement et ne plus être active.
    if membership is None or membership.status == Membership.Status.ACTIVE:
        return
    services.forget_member(membership.organization, membership.user_id)
