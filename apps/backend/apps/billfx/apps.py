from django.apps import AppConfig


class BillFXConfig(AppConfig):
    name = "apps.billfx"
    label = "billfx"
    verbose_name = "BillFX"

    def ready(self):
        from . import handlers  # noqa: F401
