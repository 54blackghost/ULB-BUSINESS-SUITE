"""Enregistrement des événements d'audit."""

from __future__ import annotations

from common.request import get_client_ip

from .models import AuditLog

# Clés jamais conservées dans les métadonnées, même si un appelant les transmet par erreur.
_SENSITIVE_KEYS = {"token", "password", "secret", "authorization", "api_key", "access_token", "refresh_token"}


def _sanitize(value):
    if isinstance(value, dict):
        return {k: ("[masqué]" if k.lower() in _SENSITIVE_KEYS else _sanitize(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [_sanitize(v) for v in value]
    return value


def record(action: str, *, actor=None, organization=None, resource_type: str = "", resource_id="",
           metadata: dict | None = None, request=None) -> AuditLog:
    return AuditLog.objects.create(
        action=action,
        actor=actor if getattr(actor, "pk", None) else None,
        organization=organization,
        resource_type=resource_type,
        resource_id=str(resource_id or ""),
        metadata=_sanitize(metadata or {}),
        ip_address=get_client_ip(request) if request is not None else None,
        user_agent=(request.headers.get("User-Agent", "")[:300] if request is not None else ""),
        request_id=getattr(request, "request_id", "") if request is not None else "",
    )
