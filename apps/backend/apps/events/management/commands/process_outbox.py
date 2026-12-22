"""
Traite les événements outbox en attente.

    python manage.py process_outbox            # un lot puis sortie
    python manage.py process_outbox --loop     # boucle continue (worker simple)
"""

import time

from django.core.management.base import BaseCommand

from apps.events.publisher import process_pending


class Command(BaseCommand):
    help = "Traite les événements métier en attente (Transactional Outbox)."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Boucle continue.")
        parser.add_argument("--interval", type=float, default=2.0, help="Pause entre deux lots (s).")
        parser.add_argument("--batch-size", type=int, default=100)

    def handle(self, *args, **options):
        while True:
            count = process_pending(options["batch_size"])
            if count:
                self.stdout.write(f"{count} événement(s) traité(s).")
            if not options["loop"]:
                break
            time.sleep(options["interval"])
