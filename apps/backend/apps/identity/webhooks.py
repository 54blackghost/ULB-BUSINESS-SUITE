"""
Vérification des webhooks Clerk (format Svix).

Signature : HMAC-SHA256( secret, "{svix-id}.{svix-timestamp}.{corps brut}" ), encodée en base64,
transmise dans l'en-tête `svix-signature` sous la forme "v1,<sig> v1,<sig2>".

Protections :
- comparaison en temps constant (pas d'attaque temporelle) ;
- fenêtre de tolérance sur l'horodatage (anti-rejeu) ;
- déduplication par `svix-id` (voir apps.events.models.ProcessedWebhook).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import time


class WebhookVerificationError(Exception):
    pass


def _decode_secret(secret: str) -> bytes:
    if not secret:
        raise WebhookVerificationError("Secret de webhook non configuré.")
    raw = secret.split("_", 1)[1] if secret.startswith("whsec_") else secret
    try:
        return base64.b64decode(raw)
    except ValueError as exc:
        raise WebhookVerificationError("Secret de webhook mal formé.") from exc


def sign(secret: str, msg_id: str, timestamp: str, body: bytes) -> str:
    key = _decode_secret(secret)
    to_sign = f"{msg_id}.{timestamp}.".encode() + body
    return base64.b64encode(hmac.new(key, to_sign, hashlib.sha256).digest()).decode()


def verify(secret: str, headers, body: bytes, tolerance_seconds: int, now: float | None = None) -> str:
    """Vérifie le webhook et renvoie son identifiant unique (svix-id)."""
    msg_id = headers.get("svix-id", "")
    timestamp = headers.get("svix-timestamp", "")
    signature_header = headers.get("svix-signature", "")
    if not msg_id or not timestamp or not signature_header or len(msg_id) > 128:
        raise WebhookVerificationError("En-têtes Svix manquants.")

    try:
        ts = int(timestamp)
    except ValueError as exc:
        raise WebhookVerificationError("Horodatage invalide.") from exc
    current = now if now is not None else time.time()
    if abs(current - ts) > tolerance_seconds:
        raise WebhookVerificationError("Horodatage hors de la fenêtre de tolérance.")

    expected = sign(secret, msg_id, timestamp, body)
    for candidate in signature_header.split():
        version, _, value = candidate.partition(",")
        if version == "v1" and hmac.compare_digest(value, expected):
            return msg_id
    raise WebhookVerificationError("Signature invalide.")
