"""Authentification DRF par token de session Clerk (en-tête Authorization: Bearer)."""

from __future__ import annotations

import logging

from rest_framework import exceptions
from rest_framework.authentication import BaseAuthentication, get_authorization_header

from . import services
from .clerk import ClerkTokenError, verify_session_token

logger = logging.getLogger("ulb.identity.auth")


class ClerkJWTAuthentication(BaseAuthentication):
    keyword = b"bearer"

    def authenticate(self, request):
        parts = get_authorization_header(request).split()
        if not parts or parts[0].lower() != self.keyword:
            return None  # pas de tentative d'authentification => anonyme
        if len(parts) != 2:
            raise exceptions.AuthenticationFailed("En-tête d'authentification invalide.")
        try:
            token = parts[1].decode("ascii")
        except UnicodeDecodeError as exc:
            raise exceptions.AuthenticationFailed("En-tête d'authentification invalide.") from exc

        try:
            verified = verify_session_token(token)
        except ClerkTokenError as exc:
            # Le détail reste dans les logs : le client ne reçoit qu'un message générique.
            logger.info("Token Clerk rejeté : %s", exc)
            raise exceptions.AuthenticationFailed("Session invalide ou expirée.") from exc

        user = services.get_or_provision_user(verified.subject)
        if not user.is_active:
            raise exceptions.AuthenticationFailed("Compte désactivé.")
        return user, verified

    def authenticate_header(self, request) -> str:
        return 'Bearer realm="api"'
