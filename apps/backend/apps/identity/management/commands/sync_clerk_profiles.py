"""
Relit depuis Clerk le profil (email, nom, 2FA) des comptes locaux.

    python manage.py sync_clerk_profiles            # comptes sans email uniquement
    python manage.py sync_clerk_profiles --all      # tous les comptes

Utile si des comptes ont été créés sans CLERK_SECRET_KEY ou sans webhook.
"""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from ...models import User
from ...services import refresh_profile


class Command(BaseCommand):
    help = "Resynchronise les profils utilisateurs depuis Clerk."

    def add_arguments(self, parser):
        parser.add_argument("--all", action="store_true", help="Tous les comptes, pas seulement ceux sans email.")

    def handle(self, *args, all=False, **options):
        if not settings.CLERK_SECRET_KEY:
            raise CommandError("CLERK_SECRET_KEY est vide : impossible de lire les profils Clerk.")
        users = User.objects.filter(clerk_user_id__isnull=False, is_active=True)
        if not all:
            users = users.filter(email__isnull=True)
        ok = 0
        for user in users:
            if refresh_profile(user):
                ok += 1
                self.stdout.write(f"  {user.clerk_user_id} -> {user.email or '(aucun email principal)'}")
        self.stdout.write(self.style.SUCCESS(f"{ok} profil(s) resynchronisé(s)."))
