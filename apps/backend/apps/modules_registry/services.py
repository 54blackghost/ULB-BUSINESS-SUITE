"""Activation / désactivation des logiciels FX pour une organisation."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.audit.services import record
from apps.events.publisher import publish
from apps.subscriptions.services import entitled_module_codes
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from .models import Module, OrganizationModule


def active_module_codes(organization) -> set[str]:
    return set(OrganizationModule.objects.filter(organization=organization, status=OrganizationModule.Status.ACTIVE)
               .values_list("module__code", flat=True))


def usable_module_codes(organization) -> set[str]:
    """Modules réellement utilisables : activés ET inclus dans l'abonnement vivant."""
    return active_module_codes(organization) & entitled_module_codes(organization)


@transaction.atomic
def activate(actor_membership, module_code: str, request=None) -> OrganizationModule:
    org = actor_membership.organization
    module = Module.objects.filter(code=module_code).prefetch_related("requires").first()
    if module is None or not module.is_public:
        raise NotFoundError("Logiciel introuvable.", code="module_not_found")
    if not module.is_activable:
        raise DomainError("Ce logiciel n'est pas encore disponible.", code="module_unavailable")
    if module.code not in entitled_module_codes(org):
        raise ForbiddenError("Votre abonnement n'inclut pas ce logiciel.", code="module_not_in_plan")

    active = active_module_codes(org)
    missing = [m.code for m in module.requires.all() if m.code not in active]
    if missing:
        raise DomainError("Des logiciels requis doivent être activés d'abord.", code="module_dependencies_missing",
                          details={"requires": missing})

    om, created = OrganizationModule.objects.select_for_update().get_or_create(
        organization=org, module=module,
        defaults={"status": OrganizationModule.Status.ACTIVE, "activated_at": timezone.now(),
                  "activated_by": actor_membership.user})
    if not created:
        if om.status == OrganizationModule.Status.ACTIVE:
            raise ConflictError("Ce logiciel est déjà activé.", code="module_already_active")
        om.status = OrganizationModule.Status.ACTIVE
        om.activated_at = timezone.now()
        om.activated_by = actor_membership.user
        om.deactivated_at = None
        om.save()

    record("module.activated", actor=actor_membership.user, organization=org, resource_type="module",
           resource_id=module.code, request=request)
    publish("module.activated", {"module": module.code}, organization_id=org.id)
    return om


@transaction.atomic
def deactivate(actor_membership, module_code: str, request=None) -> OrganizationModule:
    org = actor_membership.organization
    om = (OrganizationModule.objects.select_for_update().select_related("module")
          .filter(organization=org, module__code=module_code, status=OrganizationModule.Status.ACTIVE).first())
    if om is None:
        raise NotFoundError("Ce logiciel n'est pas activé.", code="module_not_active")

    dependents = list(OrganizationModule.objects.filter(
        organization=org, status=OrganizationModule.Status.ACTIVE, module__requires=om.module
    ).values_list("module__code", flat=True))
    if dependents:
        raise ConflictError("D'autres logiciels actifs dépendent de celui-ci.", code="module_has_dependents",
                            details={"required_by": dependents})

    om.status = OrganizationModule.Status.INACTIVE
    om.deactivated_at = timezone.now()
    om.save()
    record("module.deactivated", actor=actor_membership.user, organization=org, resource_type="module",
           resource_id=module_code, request=request)
    publish("module.deactivated", {"module": module_code}, organization_id=org.id)
    return om


def reconcile_entitlements(organization, *, actor=None, request=None) -> list[str]:
    """Désactive les modules qui ne sont plus couverts par l'abonnement. Renvoie leurs codes."""
    allowed = entitled_module_codes(organization)
    to_disable = OrganizationModule.objects.filter(organization=organization,
                                                   status=OrganizationModule.Status.ACTIVE).exclude(
        module__code__in=allowed)
    codes = list(to_disable.values_list("module__code", flat=True))
    if codes:
        to_disable.update(status=OrganizationModule.Status.INACTIVE, deactivated_at=timezone.now())
        for code in codes:
            publish("module.deactivated", {"module": code, "reason": "entitlement_lost"},
                    organization_id=organization.id)
    return codes
