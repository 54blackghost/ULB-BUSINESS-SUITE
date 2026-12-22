"""
Services du domaine Identity : synchronisation Clerk -> Django.

Deux chemins mènent à la création d'un utilisateur local :
1. Webhook `user.created` (chemin nominal, asynchrone).
2. Première requête authentifiée (« provisioning à la volée ») si le webhook
   n'est pas encore arrivé. Les deux sont idempotents.
"""

from __future__ import annotations

import logging

from django.db import IntegrityError, transaction

from apps.events.publisher import publish

from .clerk import ClerkAPIError, fetch_user
from .models import User

logger = logging.getLogger("ulb.identity")


def _primary_email(data: dict) -> tuple[str | None, bool]:
    primary_id = data.get("primary_email_address_id")
    for item in data.get("email_addresses") or []:
        if item.get("id") == primary_id:
            email = (item.get("email_address") or "").strip().lower() or None
            verified = (item.get("verification") or {}).get("status") == "verified"
            return email, verified
    return None, False


def apply_clerk_payload(user: User, data: dict) -> User:
    """Applique un profil Clerk à l'utilisateur local, en ignorant les données plus anciennes."""
    updated_at = data.get("updated_at")
    if isinstance(updated_at, int) and user.clerk_updated_at and updated_at < user.clerk_updated_at:
        logger.info("Profil Clerk obsolète ignoré pour %s", user.clerk_user_id)
        return user

    email, verified = _primary_email(data)
    if email:
        # Clerk garantit l'unicité de l'email : un autre compte local portant cet email
        # est forcément une projection périmée. On libère l'email sans fusionner les comptes.
        User.objects.filter(email=email).exclude(pk=user.pk).update(email=None, email_verified=False)
    user.email = email
    user.email_verified = verified
    user.first_name = (data.get("first_name") or "")[:150]
    user.last_name = (data.get("last_name") or "")[:150]
    image = data.get("image_url") or ""
    user.avatar_url = image if image.startswith("https://") else ""
    user.mfa_enabled = data.get("two_factor_enabled") is True
    if isinstance(updated_at, int):
        user.clerk_updated_at = updated_at
    user.save()
    return user


PROFILE_RETRY_SECONDS = 600


def refresh_profile(user: User) -> bool:
    """Relit le profil Clerk d'un utilisateur (email, nom, 2FA). Renvoie True si appliqué."""
    try:
        profile = fetch_user(user.clerk_user_id)
    except ClerkAPIError:
        logger.warning("Profil Clerk indisponible pour %s.", user.clerk_user_id)
        return False
    if not profile:
        return False
    apply_clerk_payload(user, profile)
    return True


def _complete_missing_profile(user: User) -> None:
    """
    Un compte créé sans profil (clé secrète absente, Clerk injoignable, webhook non reçu)
    reste sans email : invitations et console ULB deviennent impossibles. On retente la
    lecture du profil, au plus une fois toutes les PROFILE_RETRY_SECONDS par compte.
    """
    from django.conf import settings
    from django.core.cache import cache

    if user.email or not settings.CLERK_SECRET_KEY:
        return
    if cache.add(f"clerk-profile-retry:{user.pk}", 1, PROFILE_RETRY_SECONDS):
        refresh_profile(user)


def get_or_provision_user(clerk_user_id: str) -> User:
    user = User.objects.filter(clerk_user_id=clerk_user_id).first()
    if user is not None:
        _complete_missing_profile(user)
        return user

    try:
        with transaction.atomic():
            user = User.objects.create_user(clerk_user_id=clerk_user_id)
    except IntegrityError:
        # Course entre deux requêtes simultanées : l'autre a créé le compte.
        return User.objects.get(clerk_user_id=clerk_user_id)

    try:
        profile = fetch_user(clerk_user_id)
    except ClerkAPIError:
        logger.warning("Profil Clerk indisponible pour %s ; le webhook complétera.", clerk_user_id)
        profile = None
    if profile:
        apply_clerk_payload(user, profile)
    publish("user.created", {"user_id": str(user.id)})
    return user


def handle_clerk_event(event_type: str, data: dict) -> None:
    clerk_user_id = data.get("id")
    if not isinstance(clerk_user_id, str) or not clerk_user_id.startswith("user_"):
        logger.warning("Webhook Clerk sans identifiant utilisateur valide (%s)", event_type)
        return

    if event_type in ("user.created", "user.updated"):
        user, created = User.objects.get_or_create(clerk_user_id=clerk_user_id)
        if created:
            user.set_unusable_password()
        apply_clerk_payload(user, data)
        if created:
            publish("user.created", {"user_id": str(user.id)})
    elif event_type == "user.deleted":
        user = User.objects.filter(clerk_user_id=clerk_user_id).first()
        if user is None:
            return
        # Désactivation + minimisation des données personnelles. Les traces d'audit
        # conservent l'identifiant interne (obligations de traçabilité).
        user.is_active = False
        user.email = None
        user.email_verified = False
        user.first_name = ""
        user.last_name = ""
        user.avatar_url = ""
        user.save()
        publish("user.deleted", {"user_id": str(user.id)})
    else:
        logger.debug("Événement Clerk ignoré : %s", event_type)
