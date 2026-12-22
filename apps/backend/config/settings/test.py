"""Tests automatisés (pytest). Isolés de toute ressource externe."""

from .base import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = "test-secret-key-not-used-anywhere-else-0123456789abcdefghijkl"
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:", "ATOMIC_REQUESTS": True}}
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "tests"}}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]  # vitesse des tests uniquement
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

CLERK_ISSUER = "https://clerk.test.ulb"
CLERK_JWKS_URL = "https://clerk.test.ulb/.well-known/jwks.json"
CLERK_AUTHORIZED_PARTIES = ["http://localhost:5173"]
CLERK_SECRET_KEY = ""  # aucun appel réseau en test
CLERK_WEBHOOK_SECRET = "whsec_dGVzdC13ZWJob29rLXNlY3JldC1rZXktMTIzNDU2"
OUTBOX_PROCESS_ON_COMMIT = False

REST_FRAMEWORK = {**REST_FRAMEWORK}  # noqa: F405
REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
    "anon": "1000/min",
    "user": "1000/min",
    "invitations": "1000/min",
    "invitation_accept": "1000/min",
    "organization_create": "1000/min",
    "webhooks": "1000/min",
    "countfx_sync": "1000/min",
    "countfx_export": "1000/min",
    "screentimefx_export": "1000/min",
}
