"""
Configuration commune à tous les environnements de ULB Core.

Principes :
- Aucune valeur sensible codée en dur : tout vient de l'environnement (.env en local).
- Sécurisé par défaut : DEBUG désactivé, CORS fermé, API fermée aux anonymes.
- Les fichiers dev.py / prod.py / test.py ne font que surcharger ce socle.
"""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


# --------------------------------------------------------------------------- #
# Helpers de lecture de l'environnement
# --------------------------------------------------------------------------- #
def env(name: str, default: str | None = None, *, required: bool = False) -> str | None:
    value = os.environ.get(name, default)
    if required and not value:
        raise ImproperlyConfigured(f"La variable d'environnement {name} est obligatoire.")
    return value


def env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    value = os.environ.get(name)
    return int(value) if value else default


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


# --------------------------------------------------------------------------- #
# Noyau Django
# --------------------------------------------------------------------------- #
SECRET_KEY = env("DJANGO_SECRET_KEY")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Tiers
    "rest_framework",
    "corsheaders",
    "drf_spectacular",
    # ULB Core (l'ordre compte pour les dépendances de migrations)
    "apps.identity",
    "apps.access",
    "apps.organizations",
    "apps.modules_registry",
    "apps.subscriptions",
    "apps.notifications",
    "apps.audit",
    "apps.events",
    "apps.platform",
    # Répertoire partagé + logiciels FX
    "apps.contacts",
    "apps.relancefx",
    "apps.teambox",
    "apps.billfx",
    "apps.countfx",
    "apps.screentimefx",
]

MIDDLEWARE = [
    "common.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "common.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

AUTH_USER_MODEL = "identity.User"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --------------------------------------------------------------------------- #
# Base de données
# --------------------------------------------------------------------------- #
# PostgreSQL est la cible (dev partagé, staging, prod).
# SQLite n'est toléré qu'en développement local et en tests (voir dev.py).
DATABASE_URL = env("DATABASE_URL")
DATABASES = {
    "default": dj_database_url.parse(
        DATABASE_URL or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=env_int("DB_CONN_MAX_AGE", 60),
        conn_health_checks=True,
    )
}
# Chaque requête HTTP est une transaction : une erreur annule tout
# (données métier + journal d'audit + événements outbox restent cohérents).
DATABASES["default"]["ATOMIC_REQUESTS"] = True

# --------------------------------------------------------------------------- #
# Mots de passe (uniquement pour les comptes staff de l'admin Django ;
# les utilisateurs finaux s'authentifient via Clerk)
# --------------------------------------------------------------------------- #
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 14}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --------------------------------------------------------------------------- #
# Internationalisation
# --------------------------------------------------------------------------- #
LANGUAGE_CODE = "fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# --------------------------------------------------------------------------- #
# Cache (rate limiting, JWKS). Redis en production, mémoire locale sinon.
# --------------------------------------------------------------------------- #
REDIS_URL = env("REDIS_URL")
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "ulb-core"}}

# --------------------------------------------------------------------------- #
# Django REST Framework
# --------------------------------------------------------------------------- #
REST_FRAMEWORK = {
    # Seule méthode d'authentification de l'API : token de session Clerk (Bearer).
    # Pas de cookie de session => pas de surface CSRF sur l'API.
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.identity.authentication.ClerkJWTAuthentication"],
    # Fermé par défaut : chaque vue publique doit l'ouvrir explicitement.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "common.exceptions.api_exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("THROTTLE_ANON", "30/min"),
        "user": env("THROTTLE_USER", "300/min"),
        "invitations": env("THROTTLE_INVITATIONS", "20/hour"),
        "invitation_accept": env("THROTTLE_INVITATION_ACCEPT", "10/min"),
        "organization_create": env("THROTTLE_ORG_CREATE", "10/hour"),
        "webhooks": env("THROTTLE_WEBHOOKS", "120/min"),
        "countfx_sync": env("THROTTLE_COUNTFX_SYNC", "10/hour"),
        "countfx_export": env("THROTTLE_COUNTFX_EXPORT", "30/hour"),
        "screentimefx_export": env("THROTTLE_SCREENTIMEFX_EXPORT", "30/hour"),
    },
    "NUM_PROXIES": env_int("TRUSTED_PROXY_COUNT", 0),
}

SPECTACULAR_SETTINGS = {
    "TITLE": "ULB Core API",
    "DESCRIPTION": ("API de ULB Business Suite : Core (identité, organisations, RBAC, modules, abonnements) "
                    "et logiciels Contacts, RelanceFX, TeamBox, BillFX, CountFX, ScreenTimeFX."),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
    # Noms d'enum explicites : évite les collisions (plusieurs champs "status", "kind"...)
    "ENUM_NAME_OVERRIDES": {
        "ContactKindEnum": "apps.contacts.models.Contact.Kind",
        "ContactSourceEnum": "apps.contacts.models.Contact.Source",
        "LeadOutcomeEnum": "apps.relancefx.models.Lead.Status",  # partagé avec PipelineStage.Kind
        "LeadSourceEnum": "apps.relancefx.models.Lead.Source",
        "FollowUpKindEnum": "apps.relancefx.models.FollowUp.Kind",
        "LeadActivityKindEnum": "apps.relancefx.models.LeadActivity.Kind",
        "ConversationChannelEnum": "apps.teambox.models.Conversation.Channel",
        "ConversationStatusEnum": "apps.teambox.models.Conversation.Status",
        "MessageDirectionEnum": "apps.teambox.models.Message.Direction",
        "MessageDeliveryEnum": "apps.teambox.models.Message.Delivery",
        "BillFXDocumentKindEnum": "apps.billfx.models.Document.Kind",
        "BillFXDocumentStatusEnum": "apps.billfx.models.Document.Status",
        "BillFXDocumentSourceEnum": "apps.billfx.models.Document.Source",
        "BillFXPaymentMethodEnum": "apps.billfx.models.Payment.Method",
        "CountFXEntryStatusEnum": "apps.countfx.models.Entry.Status",
        "CountFXEntrySourceEnum": "apps.countfx.models.Entry.Source",
        "CountFXJournalKindEnum": "apps.countfx.models.Journal.Kind",
        "CountFXUnpostedReasonEnum": "apps.countfx.models.UnpostedEvent.Reason",
        "ScreenTimeFXProjectStatusEnum": "apps.screentimefx.models.Project.Status",
        "ScreenTimeFXTaskStatusEnum": "apps.screentimefx.models.Task.Status",
        "ScreenTimeFXTaskPriorityEnum": "apps.screentimefx.models.Task.Priority",
        "ScreenTimeFXTimeSourceEnum": "apps.screentimefx.models.TimeEntry.Source",
        "OrganizationStatusEnum": "apps.organizations.models.Organization.Status",
        "MembershipStatusEnum": "apps.organizations.models.Membership.Status",
        "InvitationStatusEnum": "apps.organizations.models.Invitation.Status",
        "ModuleStatusEnum": "apps.modules_registry.models.Module.Status",
        "SubscriptionStatusEnum": "apps.subscriptions.models.Subscription.Status",
        "PlatformStaffRoleEnum": "apps.platform.models.PlatformStaff.Role",
    },
}
API_DOCS_ENABLED = env_bool("API_DOCS_ENABLED", False)

# --------------------------------------------------------------------------- #
# CORS : liste blanche stricte des origines frontend
# --------------------------------------------------------------------------- #
CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_ALLOW_CREDENTIALS = False  # token Bearer, jamais de cookie cross-origin
CORS_URLS_REGEX = r"^/api/.*$"
CORS_ALLOW_HEADERS = ["accept", "authorization", "content-type", "x-request-id"]
CORS_EXPOSE_HEADERS = ["x-request-id", "retry-after"]
CORS_PREFLIGHT_MAX_AGE = 600

# --------------------------------------------------------------------------- #
# En-têtes de sécurité HTTP
# --------------------------------------------------------------------------- #
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "")
DATA_UPLOAD_MAX_MEMORY_SIZE = 1 * 1024 * 1024  # 1 Mo : l'API ne reçoit que du JSON
DATA_UPLOAD_MAX_NUMBER_FIELDS = 200

# Admin Django : désactivé par défaut, chemin non devinable si activé.
ADMIN_ENABLED = env_bool("ADMIN_ENABLED", False)
ADMIN_URL_PATH = env("ADMIN_URL_PATH", "ulb-admin-change-me/")

# --------------------------------------------------------------------------- #
# Clerk (authentification)
# --------------------------------------------------------------------------- #
CLERK_ISSUER = env("CLERK_ISSUER", "")  # ex. https://xxx.clerk.accounts.dev
CLERK_JWKS_URL = env("CLERK_JWKS_URL", "") or (
    f"{CLERK_ISSUER.rstrip('/')}/.well-known/jwks.json" if CLERK_ISSUER else ""
)
CLERK_AUTHORIZED_PARTIES = env_list("CLERK_AUTHORIZED_PARTIES", "http://localhost:5173")
CLERK_SECRET_KEY = env("CLERK_SECRET_KEY", "")
CLERK_WEBHOOK_SECRET = env("CLERK_WEBHOOK_SECRET", "")
CLERK_API_URL = env("CLERK_API_URL", "https://api.clerk.com/v1")
CLERK_JWT_LEEWAY_SECONDS = env_int("CLERK_JWT_LEEWAY_SECONDS", 5)
CLERK_JWKS_CACHE_SECONDS = env_int("CLERK_JWKS_CACHE_SECONDS", 3600)
CLERK_HTTP_TIMEOUT_SECONDS = env_int("CLERK_HTTP_TIMEOUT_SECONDS", 5)
WEBHOOK_TOLERANCE_SECONDS = env_int("WEBHOOK_TOLERANCE_SECONDS", 300)

# --------------------------------------------------------------------------- #
# Double authentification (preuve lue dans le claim `fva` du token Clerk)
# --------------------------------------------------------------------------- #
# true => tout utilisateur doit avoir vérifié un second facteur pour accéder aux
# données d'une organisation (sinon chaque organisation choisit via `require_mfa`).
MFA_REQUIRED_FOR_ALL = env_bool("MFA_REQUIRED_FOR_ALL", False)
# Fenêtre de re-vérification pour les actions sensibles côté client (ex. retirer la 2FA obligatoire).
MFA_REVERIFY_MINUTES = env_int("MFA_REVERIFY_MINUTES", 10)
# Console plateforme : 2FA toujours obligatoire. Lecture : second facteur vérifié depuis
# moins de N minutes ; écriture : depuis moins de M minutes (re-vérification « step-up »).
PLATFORM_MFA_MAX_AGE_MINUTES = env_int("PLATFORM_MFA_MAX_AGE_MINUTES", 720)
PLATFORM_MFA_RECENT_MINUTES = env_int("PLATFORM_MFA_RECENT_MINUTES", 10)

# --------------------------------------------------------------------------- #
# Règles métier ULB Core
# --------------------------------------------------------------------------- #
FRONTEND_URL = env("FRONTEND_URL", "http://localhost:5173")
INVITATION_TTL = timedelta(days=env_int("INVITATION_TTL_DAYS", 7))
MAX_ORGANIZATIONS_PER_USER = env_int("MAX_ORGANIZATIONS_PER_USER", 10)
DEFAULT_PLAN_CODE = env("DEFAULT_PLAN_CODE", "starter")
# En dev sans Celery : traiter les événements outbox juste après le commit.
OUTBOX_PROCESS_ON_COMMIT = env_bool("OUTBOX_PROCESS_ON_COMMIT", False)
OUTBOX_MAX_ATTEMPTS = env_int("OUTBOX_MAX_ATTEMPTS", 8)

# --------------------------------------------------------------------------- #
# Email
# --------------------------------------------------------------------------- #
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", "ULB Business Suite <no-reply@ulb.local>")

# --------------------------------------------------------------------------- #
# Journalisation (jamais de token ni de secret dans les logs)
# --------------------------------------------------------------------------- #
LOG_LEVEL = env("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {"request_id": {"()": "common.logging.RequestIDFilter"}},
    "formatters": {
        "standard": {"format": "%(asctime)s %(levelname)s [%(name)s] [req=%(request_id)s] %(message)s"},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "standard", "filters": ["request_id"]},
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.security": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "ulb": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}
