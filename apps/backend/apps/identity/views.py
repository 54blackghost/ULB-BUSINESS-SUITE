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

from . import services, webhooks
from .serializers import MeSerializer, MeUpdateSerializer

logger = logging.getLogger("ulb.identity.webhooks")


class MeView(APIView):
    @extend_schema(responses=MeSerializer, tags=["identity"])
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=MeUpdateSerializer, responses=MeSerializer, tags=["identity"])
    def patch(self, request):
        serializer = MeUpdateSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(MeSerializer(request.user).data)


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
