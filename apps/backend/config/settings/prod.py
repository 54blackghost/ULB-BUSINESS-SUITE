"""
Staging et production.

Ce fichier refuse de démarrer si une configuration critique manque
(principe « fail fast ») : mieux vaut un serveur qui ne démarre pas
qu'un serveur qui démarre sans protection.
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403
from .base import CLERK_AUTHORIZED_PARTIES, CLERK_ISSUER, CLERK_WEBHOOK_SECRET, DATABASE_URL, env, env_int

DEBUG = False
SECRET_KEY = env("DJANGO_SECRET_KEY", required=True)

_errors = []
if len(SECRET_KEY or "") < 50:
    _errors.append("DJANGO_SECRET_KEY doit contenir au moins 50 caractères aléatoires.")
if not DATABASE_URL or not DATABASE_URL.startswith(("postgres://", "postgresql://")):
    _errors.append("DATABASE_URL doit pointer vers PostgreSQL en production.")
if not CLERK_ISSUER.startswith("https://"):
    _errors.append("CLERK_ISSUER doit être une URL https.")
if not CLERK_AUTHORIZED_PARTIES or any(not p.startswith("https://") for p in CLERK_AUTHORIZED_PARTIES):
    _errors.append("CLERK_AUTHORIZED_PARTIES doit lister des origines https.")
if not CLERK_WEBHOOK_SECRET:
    _errors.append("CLERK_WEBHOOK_SECRET est obligatoire.")
if _errors:
    raise ImproperlyConfigured("Configuration de production invalide :\n- " + "\n- ".join(_errors))

# HTTPS obligatoire
SECURE_SSL_REDIRECT = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_HSTS_SECONDS = env_int("SECURE_HSTS_SECONDS", 31536000)
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
