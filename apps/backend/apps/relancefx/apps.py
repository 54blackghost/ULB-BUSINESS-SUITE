from django.apps import AppConfig


class RelanceFXConfig(AppConfig):
    name = "apps.relancefx"
    label = "relancefx"
    verbose_name = "RelanceFX"

    def ready(self):
        from . import handlers  # noqa: F401
