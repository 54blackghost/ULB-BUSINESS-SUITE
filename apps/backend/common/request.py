"""Utilitaires liés à la requête HTTP."""

from __future__ import annotations

import ipaddress

from django.conf import settings


def get_client_ip(request) -> str | None:
    """
    Adresse IP du client, résistante à l'usurpation.

    X-Forwarded-For n'est lu que si l'application est derrière un nombre connu de
    proxies de confiance (TRUSTED_PROXY_COUNT) ; sinon un attaquant pourrait
    y écrire n'importe quelle valeur.
    """
    proxies = settings.REST_FRAMEWORK.get("NUM_PROXIES") or 0
    candidate = request.META.get("REMOTE_ADDR")
    if proxies:
        forwarded = [p.strip() for p in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
        if len(forwarded) >= proxies:
            candidate = forwarded[-proxies]
    try:
        return str(ipaddress.ip_address(candidate)) if candidate else None
    except ValueError:
        return None
