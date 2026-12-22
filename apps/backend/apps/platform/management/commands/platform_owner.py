"""
Désigne un Propriétaire de la plateforme ULB (premier accès à la console).

    python manage.py platform_owner --email vous@exemple.com

La personne doit s'être connectée au moins une fois à ULB (compte créé via Clerk).
C'est la SEULE façon de créer un accès sans Propriétaire existant : elle exige un
accès au serveur. Ensuite, les accès se gèrent depuis la console (/platform/team).
"""

from django.core.management.base import BaseCommand, CommandError

from common.exceptions import DomainError

from ...services import bootstrap_owner


class Command(BaseCommand):
    help = "Désigne un Propriétaire de la plateforme ULB."

    def add_arguments(self, parser):
        parser.add_argument("--email", required=True)

    def handle(self, *args, email, **options):
        try:
            staff = bootstrap_owner(email)
        except DomainError as exc:
            raise CommandError(str(exc.detail)) from exc
        self.stdout.write(self.style.SUCCESS(f"{staff.user.email} est Propriétaire de la plateforme ULB."))
        self.stdout.write("Rappel : la console exige la double authentification (2FA) sur ce compte.")
