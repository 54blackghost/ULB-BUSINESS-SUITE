"""Développement local. Jamais utilisé en staging ni en production."""

from .base import *  # noqa: F401,F403
from .base import env, env_bool

DEBUG = env_bool("DJANGO_DEBUG", True)

# Clé de dev uniquement si aucune n'est fournie : elle ne protège rien de réel.
SECRET_KEY = env("DJANGO_SECRET_KEY") or "dev-insecure-key-never-use-in-production-0123456789abcdef"

API_DOCS_ENABLED = env_bool("API_DOCS_ENABLED", True)
OUTBOX_PROCESS_ON_COMMIT = env_bool("OUTBOX_PROCESS_ON_COMMIT", True)
