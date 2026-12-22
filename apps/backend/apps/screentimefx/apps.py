from django.apps import AppConfig


class ScreenTimeFXConfig(AppConfig):
    name = "apps.screentimefx"
    label = "screentimefx"
    verbose_name = "ScreenTimeFX"

    def ready(self):
        from . import handlers  # noqa: F401
