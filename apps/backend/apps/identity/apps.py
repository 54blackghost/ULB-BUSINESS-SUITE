from django.apps import AppConfig


class IdentityConfig(AppConfig):
    name = "apps.identity"
    label = "identity"
    verbose_name = "Identity"

    def ready(self):
        from . import schema  # noqa: F401 — enregistre l'extension OpenAPI
