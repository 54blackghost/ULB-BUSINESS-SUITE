from django.apps import AppConfig


class IdentityConfig(AppConfig):
    name = "apps.identity"
    label = "identity"
    verbose_name = "Identity"

    def ready(self):
        from . import checks, schema  # noqa: F401 — vérifications de config + extension OpenAPI
