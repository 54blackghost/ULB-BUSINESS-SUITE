"""Réactions du domaine Organizations aux événements d'autres domaines."""

from apps.events.publisher import subscriber

from .models import Membership


@subscriber("user.deleted")
def suspend_memberships_of_deleted_user(event):
    """Un compte supprimé dans Clerk perd immédiatement l'accès à toutes ses organisations."""
    Membership.objects.filter(user_id=event.payload["user_id"], status=Membership.Status.ACTIVE).update(
        status=Membership.Status.SUSPENDED)
