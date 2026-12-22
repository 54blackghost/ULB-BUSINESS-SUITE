from django.apps import AppConfig


class OrganizationsConfig(AppConfig):
    name = "apps.organizations"
    label = "organizations"
    verbose_name = "Organisations"

    def ready(self):
        from . import handlers  # noqa: F401 — enregistre les abonnés aux événements
