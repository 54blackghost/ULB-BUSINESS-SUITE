from django.apps import AppConfig


class TeamBoxConfig(AppConfig):
    name = "apps.teambox"
    label = "teambox"
    verbose_name = "TeamBox"

    def ready(self):
        from . import handlers  # noqa: F401
