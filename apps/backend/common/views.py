"""Endpoints techniques."""

from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    """Sonde de disponibilité. Ne divulgue aucune information de version ni de configuration."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: dict, 503: dict}, tags=["system"])
    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
            return Response({"status": "ok"})
        except Exception:  # noqa: BLE001 — une sonde ne doit jamais planter
            return Response({"status": "degraded"}, status=503)
