from django.apps import AppConfig


class CountFXConfig(AppConfig):
    name = "apps.countfx"
    label = "countfx"
    verbose_name = "CountFX"

    def ready(self):
        from . import handlers  # noqa: F401
