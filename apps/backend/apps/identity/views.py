"""Endpoints du domaine Identity."""

from __future__ import annotations

import json
import logging

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.events.models import ProcessedWebhook

from . import mfa, services, webhooks
from .serializers import MeSerializer, MeUpdateSerializer

logger = logging.getLogger("ulb.identity.webhooks")


def _me_payload(request) -> dict:
    """
    Profil + état de sécurité de la SESSION courante.

    `session_mfa_verified` vient du token signé (claim fva) ; `platform_role` indique à
    l'interface s'il faut proposer la console d'administration ULB. Ce sont des
    indications d'affichage : chaque route protégée revérifie tout côté serveur.
    """
    from apps.platform.services import get_active_staff

    staff = get_active_staff(request.user)
    return {**MeSerializer(request.user).data,
            "session_mfa_verified": mfa.has_verified_mfa(request),
            "platform_role": staff.role if staff else None}


class MeView(APIView):
    @extend_schema(responses=MeSerializer, tags=["identity"])
    def get(self, request):
        return Response(_me_payload(request))

    @extend_schema(request=MeUpdateSerializer, responses=MeSerializer, tags=["identity"])
    def patch(self, request):
        serializer = MeUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(_me_payload(request))


class MfaConfirmView(APIView):
    """
    Confirme que la session courante a vérifié un second facteur récemment.

    Utilisée juste après l'activation de la 2FA : la session ouverte avant l'activation
    ne porte pas encore de preuve de second facteur. L'appel renvoie l'indice de
    re-vérification Clerk ; une fois le code saisi, la session est « élevée ».
    """

    @extend_schema(request=None, responses={200: dict}, tags=["identity"])
    def post(self, request):
        mfa.request_reverification(request, settings.MFA_REVERIFY_MINUTES)
        return Response({"session_mfa_verified": True})


class ClerkWebhookView(APIView):
    """
    Réception des webhooks Clerk.

    Pas d'authentification par token : l'authenticité est prouvée par la signature Svix.
    Toute requête non signée correctement reçoit 400 sans détail.
    """

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_scope = "webhooks"

    @extend_schema(exclude=True)
    def post(self, request):
        body = request.body  # corps brut, indispensable pour la signature
        try:
            msg_id = webhooks.verify(settings.CLERK_WEBHOOK_SECRET, request.headers, body,
                                     settings.WEBHOOK_TOLERANCE_SECONDS)
        except webhooks.WebhookVerificationError as exc:
            logger.warning("Webhook Clerk rejeté : %s", exc)
            return Response({"error": {"code": "invalid_signature", "message": "Signature invalide.",
                                       "details": None, "request_id": request.request_id}},
                            status=status.HTTP_400_BAD_REQUEST)

        try:
            event = json.loads(body)
        except ValueError:
            return Response(status=status.HTTP_400_BAD_REQUEST)

        _, created = ProcessedWebhook.objects.get_or_create(provider="clerk", event_id=msg_id,
                                                            defaults={"event_type": str(event.get("type", ""))[:100]})
        if not created:
            return Response({"status": "duplicate"})  # idempotence : déjà traité

        services.handle_clerk_event(str(event.get("type", "")), event.get("data") or {})
        return Response({"status": "ok"})
