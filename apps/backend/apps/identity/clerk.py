"""
Intégration Clerk : vérification des tokens de session et lecture des profils.

Un token n'est JAMAIS considéré valide parce qu'il est décodable. La vérification
complète comprend : algorithme imposé (RS256), clé publique sélectionnée par `kid`
dans le JWKS officiel, signature, émetteur, expiration / nbf / iat, sujet,
et partie autorisée (`azp`) contre la liste blanche des origines frontend.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

import jwt
from django.conf import settings

logger = logging.getLogger("ulb.identity.clerk")

ALLOWED_ALGORITHMS = ["RS256"]
MAX_TOKEN_LENGTH = 8192
USER_AGENT = "ulb-core/1.0"


class ClerkTokenError(Exception):
    """Token rejeté. Le message est destiné aux logs, jamais renvoyé tel quel au client."""


class ClerkAPIError(Exception):
    pass


def _build_request(url: str, headers: dict | None = None) -> urllib.request.Request:
    # User-Agent explicite : Cloudflare (devant l'API Clerk) rejette celui de urllib
    # par défaut (« Python-urllib », erreur 1010 → 403).
    return urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": USER_AGENT,  # noqa: S310
                                                **(headers or {})})


def _http_get_json(url: str, headers: dict | None = None) -> dict:
    if not url.startswith("https://"):
        raise ClerkAPIError("Seules les URL https sont autorisées pour Clerk.")
    req = _build_request(url, headers)
    try:
        with urllib.request.urlopen(req, timeout=settings.CLERK_HTTP_TIMEOUT_SECONDS) as resp:  # noqa: S310
            return json.loads(resp.read(1_000_000))
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        raise ClerkAPIError(f"Échec d'appel Clerk : {type(exc).__name__}") from exc


class JWKSCache:
    """
    Cache thread-safe des clés publiques Clerk.

    - Les clés sont conservées `CLERK_JWKS_CACHE_SECONDS`.
    - Un `kid` inconnu déclenche un rechargement (rotation de clés), mais au plus
      une fois toutes les `min_refresh_interval` secondes pour qu'un attaquant
      envoyant des `kid` aléatoires ne puisse pas transformer l'API en amplificateur
      de requêtes vers Clerk.
    """

    def __init__(self, min_refresh_interval: int = 30):
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched_at = 0.0
        self._lock = threading.Lock()
        self._min_refresh_interval = min_refresh_interval

    def _fetch(self) -> None:
        data = _http_get_json(settings.CLERK_JWKS_URL)
        keys = {}
        for raw in data.get("keys", []):
            if raw.get("kty") != "RSA" or not raw.get("kid"):
                continue
            if raw.get("use") not in (None, "sig"):
                continue
            keys[raw["kid"]] = jwt.PyJWK(raw, algorithm="RS256")
        if not keys:
            raise ClerkAPIError("JWKS Clerk vide ou invalide.")
        self._keys = keys
        self._fetched_at = time.monotonic()

    def get_key(self, kid: str) -> jwt.PyJWK:
        with self._lock:
            age = time.monotonic() - self._fetched_at
            expired = age > settings.CLERK_JWKS_CACHE_SECONDS
            if expired or (kid not in self._keys and age > self._min_refresh_interval):
                self._fetch()
            key = self._keys.get(kid)
        if key is None:
            raise ClerkTokenError("kid inconnu")
        return key

    def clear(self) -> None:
        with self._lock:
            self._keys = {}
            self._fetched_at = 0.0


jwks_cache = JWKSCache()


@dataclass(frozen=True)
class VerifiedClaims:
    subject: str
    session_id: str | None
    claims: dict


def verify_session_token(token: str) -> VerifiedClaims:
    if not settings.CLERK_ISSUER or not settings.CLERK_JWKS_URL:
        raise ClerkTokenError("Clerk n'est pas configuré (CLERK_ISSUER manquant).")
    if not token or len(token) > MAX_TOKEN_LENGTH:
        raise ClerkTokenError("Longueur de token invalide")

    try:
        header = jwt.get_unverified_header(token)  # uniquement pour choisir la clé
    except jwt.PyJWTError as exc:
        raise ClerkTokenError("En-tête JWT illisible") from exc

    if header.get("alg") not in ALLOWED_ALGORITHMS:
        raise ClerkTokenError(f"Algorithme refusé : {header.get('alg')!r}")
    kid = header.get("kid")
    if not kid or not isinstance(kid, str):
        raise ClerkTokenError("kid absent")

    try:
        key = jwks_cache.get_key(kid)
    except ClerkAPIError as exc:
        raise ClerkTokenError("JWKS indisponible") from exc

    try:
        claims = jwt.decode(
            token,
            key=key,
            algorithms=ALLOWED_ALGORITHMS,
            issuer=settings.CLERK_ISSUER,
            leeway=settings.CLERK_JWT_LEEWAY_SECONDS,
            options={"require": ["exp", "iat", "nbf", "iss", "sub"], "verify_aud": False},
        )
    except jwt.PyJWTError as exc:
        raise ClerkTokenError(f"Token invalide : {type(exc).__name__}") from exc

    # azp = origine du frontend ayant obtenu le token. Bloque la réutilisation
    # d'un token émis pour un autre site utilisant la même instance Clerk.
    azp = claims.get("azp")
    if settings.CLERK_AUTHORIZED_PARTIES and azp not in settings.CLERK_AUTHORIZED_PARTIES:
        raise ClerkTokenError(f"azp non autorisé : {azp!r}")

    sub = claims.get("sub")
    if not isinstance(sub, str) or not sub.startswith("user_") or len(sub) > 64:
        raise ClerkTokenError("sub invalide")

    return VerifiedClaims(subject=sub, session_id=claims.get("sid"), claims=claims)


def fetch_user(clerk_user_id: str) -> dict | None:
    """Lit le profil d'un utilisateur via l'API Backend Clerk (nécessite CLERK_SECRET_KEY)."""
    if not settings.CLERK_SECRET_KEY:
        return None
    url = f"{settings.CLERK_API_URL.rstrip('/')}/users/{clerk_user_id}"
    return _http_get_json(url, headers={"Authorization": f"Bearer {settings.CLERK_SECRET_KEY}"})
