"""
Publication et traitement des événements métier.

Usage dans un service (à l'intérieur de la transaction) :

    publish("member.invited", {"invitation_id": str(inv.id)}, organization_id=org.id)

Abonnement depuis un autre domaine (fichier handlers.py chargé au démarrage) :

    @subscriber("member.invited")
    def notify_inviter(event): ...

Traitement :
- dev : automatiquement après le commit si OUTBOX_PROCESS_ON_COMMIT=True ;
- autres environnements : `python manage.py process_outbox` (planifié, ou Celery plus tard).

Les handlers doivent être idempotents (livraison « au moins une fois »).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from collections.abc import Callable
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

logger = logging.getLogger("ulb.events")

_handlers: dict[str, list[Callable]] = defaultdict(list)


def subscriber(event_type: str):
    def decorator(func: Callable) -> Callable:
        if func not in _handlers[event_type]:
            _handlers[event_type].append(func)
        return func

    return decorator


def publish(event_type: str, payload: dict, *, organization_id=None):
    from .models import OutboxEvent

    event = OutboxEvent.objects.create(
        event_type=event_type,
        payload=payload,
        organization_id=organization_id,
        available_at=timezone.now(),
    )
    if settings.OUTBOX_PROCESS_ON_COMMIT:
        transaction.on_commit(lambda: process_event_id(event.id))
    return event


def _backoff(attempts: int) -> timedelta:
    return timedelta(seconds=min(3600, 2 ** attempts * 5))


def _run(event) -> None:
    from .models import OutboxEvent

    try:
        with transaction.atomic():
            for handler in _handlers.get(event.event_type, []):
                handler(event)
    except Exception as exc:  # noqa: BLE001 — un handler défaillant ne doit pas bloquer la file
        event.attempts += 1
        event.last_error = f"{type(exc).__name__}: {exc}"[:2000]
        if event.attempts >= settings.OUTBOX_MAX_ATTEMPTS:
            event.status = OutboxEvent.Status.FAILED
            logger.error("Événement %s abandonné après %s tentatives", event.id, event.attempts)
        else:
            event.available_at = timezone.now() + _backoff(event.attempts)
        event.save(update_fields=["attempts", "last_error", "status", "available_at"])
        logger.exception("Échec du traitement de l'événement %s (%s)", event.id, event.event_type)
        return
    event.status = OutboxEvent.Status.DONE
    event.processed_at = timezone.now()
    event.save(update_fields=["status", "processed_at"])


def process_event_id(event_id) -> None:
    from .models import OutboxEvent

    with transaction.atomic():
        event = (OutboxEvent.objects.select_for_update(skip_locked=True)
                 .filter(id=event_id, status=OutboxEvent.Status.PENDING).first())
        if event is not None:
            _run(event)


def process_pending(batch_size: int = 100) -> int:
    """Traite un lot d'événements en attente. Sûr en exécution concurrente (SKIP LOCKED)."""
    from .models import OutboxEvent

    processed = 0
    with transaction.atomic():
        events = list(
            OutboxEvent.objects.select_for_update(skip_locked=True)
            .filter(status=OutboxEvent.Status.PENDING, available_at__lte=timezone.now())
            .order_by("created_at")[:batch_size]
        )
        for event in events:
            _run(event)
            processed += 1
    return processed
