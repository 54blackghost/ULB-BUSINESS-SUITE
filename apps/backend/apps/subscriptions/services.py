"""
Abonnements et droits d'accès (entitlements).

Les entitlements d'une organisation = modules et limites de son abonnement vivant.
Ce module est la seule source de vérité pour répondre à « cette organisation
a-t-elle droit à X ? ». Aucune décision ne repose sur une donnée du frontend.

Paiement : aucun prestataire n'est encore branché (choix par pays à valider :
CinetPay, Paystack, Flutterwave, Stripe…). Une offre payante sans période d'essai
renvoie donc 402 `payment_provider_not_configured`. Voir docs/backend/subscriptions.md.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.audit.services import record
from apps.events.publisher import publish
from common.exceptions import ConflictError, DomainError, NotFoundError, PaymentRequiredError

from .models import LIVE_STATUSES, Plan, Subscription


def get_live_subscription(organization) -> Subscription | None:
    sub = (Subscription.objects.select_related("plan")
           .filter(organization=organization, status__in=LIVE_STATUSES).first())
    if sub is None:
        return None
    now = timezone.now()
    # Expiration paresseuse : une période échue n'ouvre plus aucun droit, même si
    # la tâche de maintenance n'est pas encore passée.
    if sub.status == Subscription.Status.TRIALING and sub.trial_ends_at and sub.trial_ends_at <= now:
        return None
    if sub.current_period_end and sub.current_period_end <= now:
        return None
    return sub


def entitled_module_codes(organization) -> set[str]:
    sub = get_live_subscription(organization)
    if sub is None:
        return set()
    return set(sub.plan.plan_modules.values_list("module__code", flat=True))


def get_limit(organization, key: str, default=None):
    sub = get_live_subscription(organization)
    if sub is None:
        return 0
    return sub.plan.limits.get(key, default)


def get_module_limit(organization, module_code: str, key: str):
    """Quota propre à un module dans l'offre courante (ex. max_leads). None = illimité."""
    sub = get_live_subscription(organization)
    if sub is None:
        return 0
    pm = sub.plan.plan_modules.filter(module__code=module_code).first()
    return pm.limits.get(key) if pm else 0


def _period_end(plan: Plan, start):
    if plan.is_free:
        return None
    return start + (timedelta(days=365) if plan.billing_interval == Plan.Interval.YEAR else timedelta(days=30))


def start_default_subscription(organization) -> Subscription | None:
    plan = Plan.objects.filter(code=settings.DEFAULT_PLAN_CODE, is_active=True).first()
    if plan is None:
        return None
    now = timezone.now()
    return Subscription.objects.create(organization=organization, plan=plan, status=Subscription.Status.ACTIVE,
                                       starts_at=now, current_period_start=now,
                                       current_period_end=_period_end(plan, now))


def _has_used_trial(organization) -> bool:
    return Subscription.objects.filter(organization=organization, trial_ends_at__isnull=False).exists()


@transaction.atomic
def change_plan(actor_membership, plan_code: str, request=None) -> Subscription:
    from apps.modules_registry.services import reconcile_entitlements

    org = actor_membership.organization
    plan = Plan.objects.filter(code=plan_code, is_active=True, is_public=True).first()
    if plan is None:
        raise NotFoundError("Offre introuvable.", code="plan_not_found")

    # Verrou de ligne sur l'organisation : sérialise les changements d'offre concurrents.
    type(org).objects.select_for_update().get(pk=org.pk)
    current = get_live_subscription(org)
    if current and current.plan_id == plan.id:
        raise ConflictError("Cette offre est déjà active.", code="plan_already_active")

    max_users = plan.limits.get("max_users")
    if max_users is not None:
        from apps.organizations.services import seats_used

        if seats_used(org) > max_users:
            raise ConflictError("Trop de membres pour cette offre. Retirez des membres d'abord.",
                                code="seat_limit_exceeded", details={"max_users": max_users})

    now = timezone.now()
    trial = plan.trial_days > 0 and not plan.is_free and not _has_used_trial(org)
    if not plan.is_free and not trial:
        raise PaymentRequiredError("Le paiement en ligne n'est pas encore disponible pour cette offre.",
                                   code="payment_provider_not_configured")

    # Clôture de toute souscription vivante (y compris expirée paresseusement).
    Subscription.objects.filter(organization=org, status__in=LIVE_STATUSES).update(
        status=Subscription.Status.CANCELLED, cancelled_at=now)

    if trial:
        trial_end = now + timedelta(days=plan.trial_days)
        sub = Subscription.objects.create(organization=org, plan=plan, status=Subscription.Status.TRIALING,
                                          starts_at=now, current_period_start=now, current_period_end=trial_end,
                                          trial_ends_at=trial_end)
    else:
        sub = Subscription.objects.create(organization=org, plan=plan, status=Subscription.Status.ACTIVE,
                                          starts_at=now, current_period_start=now,
                                          current_period_end=_period_end(plan, now))

    deactivated = reconcile_entitlements(org, actor=actor_membership.user, request=request)
    record("subscription.changed", actor=actor_membership.user, organization=org, resource_type="subscription",
           resource_id=sub.id, request=request,
           metadata={"from": current.plan.code if current else None, "to": plan.code, "status": sub.status,
                     "modules_deactivated": deactivated})
    publish("subscription.changed", {"subscription_id": str(sub.id), "plan": plan.code}, organization_id=org.id)
    return sub


@transaction.atomic
def cancel(actor_membership, request=None) -> Subscription:
    org = actor_membership.organization
    sub = get_live_subscription(org)
    if sub is None:
        raise NotFoundError("Aucun abonnement actif.", code="no_subscription")
    if sub.plan.is_free:
        raise DomainError("L'offre gratuite ne se résilie pas.", code="free_plan_not_cancellable")
    if sub.cancel_at_period_end:
        raise ConflictError("La résiliation est déjà programmée.", code="already_cancelled")
    sub.cancel_at_period_end = True
    sub.cancelled_at = timezone.now()
    sub.save(update_fields=["cancel_at_period_end", "cancelled_at", "updated_at"])
    record("subscription.cancel_scheduled", actor=actor_membership.user, organization=org,
           resource_type="subscription", resource_id=sub.id, request=request)
    return sub
