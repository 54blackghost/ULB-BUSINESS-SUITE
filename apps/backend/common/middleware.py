"""Middlewares transverses : identifiant de requête et en-têtes de sécurité."""

from __future__ import annotations

import re
import uuid

from django.conf import settings

from .logging import request_id_var

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9\-]{8,64}$")


class RequestIDMiddleware:
    """
    Attribue un identifiant unique à chaque requête (corrélation logs / erreurs / support).

    Un X-Request-ID entrant n'est réutilisé que s'il respecte un format strict,
    pour empêcher l'injection de contenu arbitraire dans les journaux.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming if _REQUEST_ID_RE.match(incoming) else uuid.uuid4().hex
        request.request_id = request_id
        token = request_id_var.set(request_id)
        try:
            response = self.get_response(request)
        finally:
            request_id_var.reset(token)
        response["X-Request-ID"] = request_id
        return response


class SecurityHeadersMiddleware:
    """
    En-têtes de défense en profondeur pour les réponses de l'API.

    L'API ne sert que du JSON : la CSP la plus stricte possible s'applique,
    sauf sur la documentation Swagger (activée uniquement en dev).
    """

    STRICT_CSP = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        if path.startswith("/api/v1/"):
            response.setdefault("Content-Security-Policy", self.STRICT_CSP)
            # Les réponses de l'API contiennent des données privées : jamais en cache partagé.
            response.setdefault("Cache-Control", "no-store")
            response.setdefault("Pragma", "no-cache")
            response.setdefault("Cross-Origin-Resource-Policy", "same-site")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=()")
        if not settings.DEBUG:
            response.headers.pop("Server", None)
        return response
