"""
Services de la console d'administration de la plateforme ULB.

Toutes les règles vivent ici (jamais dans les vues) :
- gestion de l'équipe ULB avec protections : pas d'escalade (catalog.can_manage_role),
  pas d'auto-modification, jamais zéro Propriétaire actif ;
- gestion des organisations clientes : suspension / réactivation motivées,
  attribution d'une offre (geste commercial, contrat hors ligne) ;
- gestion des comptes utilisateurs : désactivation / réactivation motivées.

Chaque action écrit une entrée d'audit `platform.*` (acteur, IP, motif, rôle ULB).
"""

from __future__ import annotations

from datetime import timedelta

from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.audit.services import record
from apps.events.publisher import publish
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from . import catalog
from .models import PlatformStaff


def get_active_staff(user) -> PlatformStaff | None:
    if not user or not getattr(user, "is_authenticated", False) or not user.is_active:
        return None
    return PlatformStaff.objects.filter(user=user, is_active=True).first()


def _audit(action: str, actor_staff: PlatformStaff, *, organization=None, resource_type: str, resource_id,
           metadata: dict | None = None, request=None):
    record(action, actor=actor_staff.user, organization=organization, resource_type=resource_type,
           resource_id=resource_id, request=request,
           metadata={**(metadata or {}), "platform_role": actor_staff.role})


def _active_owner_count() -> int:
    return PlatformStaff.objects.filter(role=catalog.OWNER, is_active=True, user__is_active=True).count()


# --------------------------------------------------------------------------- #
# Équipe ULB
# --------------------------------------------------------------------------- #
def _assert_can_manage(actor: PlatformStaff, role: str) -> None:
    if not catalog.can_manage_role(actor.role, role):
        raise ForbiddenError("Vous ne pouvez gérer que des rôles inférieurs au vôtre.", code="privilege_escalation")


def _get_staff_for_update(staff_id) -> PlatformStaff:
    staff = PlatformStaff.objects.select_for_update().select_related("user").filter(id=staff_id).first()
    if staff is None:
        raise NotFoundError("Membre de l'équipe introuvable.", code="staff_not_found")
    return staff


def _notify(user, title: str, message: str, *, type: str = "security", organization=None, link: str = "") -> None:
    from apps.notifications.services import notify

    notify(user, title, message, type=type, organization=organization, link=link)


@transaction.atomic
def grant_staff(actor: PlatformStaff, *, email: str, role: str, request=None) -> PlatformStaff:
    from apps.identity.models import User

    _assert_can_manage(actor, role)
    email = email.strip().lower()
    user = User.objects.filter(email=email).first()
    # La personne doit déjà avoir un compte ULB vérifié : on n'attribue jamais un accès
    # d'administration à une adresse que personne n'a prouvé posséder.
    if user is None or not user.is_active:
        raise NotFoundError("Aucun compte ULB actif pour cet email. La personne doit d'abord créer son compte.",
                            code="user_not_found")
    if not user.email_verified:
        raise ForbiddenError("L'adresse email de ce compte n'est pas vérifiée.", code="email_not_verified")
    if user.pk == actor.user_id:
        raise ForbiddenError("Vous ne pouvez pas modifier votre propre accès.", code="self_staff_change")

    staff = PlatformStaff.objects.select_for_update().filter(user=user).first()
    if staff and staff.is_active:
        raise ConflictError("Cette personne fait déjà partie de l'équipe ULB.", code="already_staff")
    if staff:
        staff.role, staff.is_active, staff.revoked_at, staff.granted_by = role, True, None, actor.user
        staff.save()
    else:
        staff = PlatformStaff.objects.create(user=user, role=role, granted_by=actor.user)

    _audit("platform.staff.granted", actor, resource_type="platform_staff", resource_id=staff.id,
           metadata={"user_id": str(user.id), "email": email, "role": role}, request=request)
    _notify(user, "Accès à la console ULB",
            f"Vous avez reçu le rôle {catalog.ROLE_LABELS[role]} dans l'équipe ULB. "
            "Activez la double authentification pour accéder à la console.", link="/platform")
    return staff


@transaction.atomic
def change_staff_role(actor: PlatformStaff, staff_id, role: str, request=None) -> PlatformStaff:
    staff = _get_staff_for_update(staff_id)
    if staff.user_id == actor.user_id:
        raise ForbiddenError("Vous ne pouvez pas modifier votre propre accès.", code="self_staff_change")
    if not staff.is_active:
        raise ConflictError("Cet accès a été révoqué.", code="staff_revoked")
    # L'acteur doit dominer l'ancien ET le nouveau rôle.
    _assert_can_manage(actor, staff.role)
    _assert_can_manage(actor, role)
    if staff.role == role:
        return staff
    if staff.role == catalog.OWNER and _active_owner_count() <= 1:
        raise ConflictError("La plateforme doit conserver au moins un Propriétaire.", code="last_platform_owner")

    old = staff.role
    staff.role = role
    staff.save(update_fields=["role", "updated_at"])
    _audit("platform.staff.role_changed", actor, resource_type="platform_staff", resource_id=staff.id,
           metadata={"user_id": str(staff.user_id), "from": old, "to": role}, request=request)
    _notify(staff.user, "Rôle ULB modifié", f"Votre rôle dans l'équipe ULB est désormais {catalog.ROLE_LABELS[role]}.")
    return staff


@transaction.atomic
def revoke_staff(actor: PlatformStaff, staff_id, request=None) -> PlatformStaff:
    staff = _get_staff_for_update(staff_id)
    if staff.user_id == actor.user_id:
        raise ForbiddenError("Vous ne pouvez pas retirer votre propre accès.", code="self_staff_change")
    if not staff.is_active:
        raise ConflictError("Cet accès a déjà été révoqué.", code="staff_revoked")
    _assert_can_manage(actor, staff.role)
    if staff.role == catalog.OWNER and _active_owner_count() <= 1:
        raise ConflictError("La plateforme doit conserver au moins un Propriétaire.", code="last_platform_owner")

    staff.is_active = False
    staff.revoked_at = timezone.now()
    staff.save(update_fields=["is_active", "revoked_at", "updated_at"])
    _audit("platform.staff.revoked", actor, resource_type="platform_staff", resource_id=staff.id,
           metadata={"user_id": str(staff.user_id), "role": staff.role}, request=request)
    _notify(staff.user, "Accès à la console ULB retiré", "Votre accès à la console d'administration ULB a été retiré.")
    return staff


def bootstrap_owner(email: str) -> PlatformStaff:
    """
    Désigne le PREMIER Propriétaire (commande `platform_owner`, accès serveur requis).
    Aucune route d'API ne permet de créer un accès sans un Propriétaire existant.
    """
    from apps.identity.models import User

    user = User.objects.filter(email=email.strip().lower(), is_active=True).first()
    if user is None:
        raise NotFoundError("Aucun compte actif pour cet email : connectez-vous d'abord une fois à ULB.",
                            code="user_not_found")
    with transaction.atomic():
        staff, created = PlatformStaff.objects.select_for_update().get_or_create(
            user=user, defaults={"role": catalog.OWNER})
        if not created:
            staff.role, staff.is_active, staff.revoked_at = catalog.OWNER, True, None
            staff.save()
        record("platform.staff.bootstrapped", actor=None, resource_type="platform_staff", resource_id=staff.id,
               metadata={"user_id": str(user.id), "email": user.email, "role": catalog.OWNER, "via": "cli"})
    return staff


# --------------------------------------------------------------------------- #
# Organisations
# --------------------------------------------------------------------------- #
def organizations_queryset():
    from apps.organizations.models import Membership, Organization

    return Organization.objects.annotate(
        member_count=Count("memberships", filter=Q(memberships__status=Membership.Status.ACTIVE), distinct=True))


def _get_org_for_update(organization_id):
    from apps.organizations.models import Organization

    org = Organization.objects.select_for_update().filter(id=organization_id).first()
    if org is None:
        raise NotFoundError("Organisation introuvable.", code="organization_not_found")
    return org


def _notify_org_admins(org, title: str, message: str) -> None:
    from apps.organizations.models import Membership

    admins = (Membership.objects.select_related("user")
              .filter(organization=org, status=Membership.Status.ACTIVE, role__is_system=True,
                      role__slug__in=["owner", "admin"]))
    for m in admins:
        _notify(m.user, title, message, organization=org)


@transaction.atomic
def suspend_organization(actor: PlatformStaff, organization_id, reason: str, request=None):
    from apps.organizations.models import Organization

    org = _get_org_for_update(organization_id)
    if org.status != Organization.Status.ACTIVE:
        raise ConflictError("Seule une organisation active peut être suspendue.", code="organization_not_active")
    org.status = Organization.Status.SUSPENDED
    org.save(update_fields=["status", "updated_at"])
    _audit("platform.organization.suspended", actor, organization=org, resource_type="organization",
           resource_id=org.id, metadata={"reason": reason}, request=request)
    publish("organization.suspended", {"organization_id": str(org.id)}, organization_id=org.id)
    _notify_org_admins(org, "Organisation suspendue",
                       f"L'accès à {org.name} a été suspendu par ULB. Contactez le support pour plus d'informations.")
    return org


@transaction.atomic
def reactivate_organization(actor: PlatformStaff, organization_id, reason: str, request=None):
    from apps.organizations.models import Organization

    org = _get_org_for_update(organization_id)
    if org.status == Organization.Status.ACTIVE:
        raise ConflictError("Cette organisation est déjà active.", code="organization_already_active")
    previous = org.status
    org.status = Organization.Status.ACTIVE
    org.deactivated_at = None
    org.save(update_fields=["status", "deactivated_at", "updated_at"])
    _audit("platform.organization.reactivated", actor, organization=org, resource_type="organization",
           resource_id=org.id, metadata={"reason": reason, "from": previous}, request=request)
    publish("organization.reactivated", {"organization_id": str(org.id)}, organization_id=org.id)
    _notify_org_admins(org, "Organisation réactivée", f"L'accès à {org.name} est rétabli.")
    return org


@transaction.atomic
def set_organization_plan(actor: PlatformStaff, organization_id, *, plan_code: str, period_days: int | None,
                          reason: str, request=None):
    """
    Attribue une offre sans paiement en ligne (contrat signé, geste commercial, partenaire…).
    Les offres non publiques (sur mesure) sont autorisées ici, et seulement ici.
    """
    from apps.modules_registry.services import reconcile_entitlements
    from apps.subscriptions.models import LIVE_STATUSES, Plan, Subscription
    from apps.subscriptions.services import _period_end, get_live_subscription

    org = _get_org_for_update(organization_id)
    plan = Plan.objects.filter(code=plan_code, is_active=True).first()
    if plan is None:
        raise NotFoundError("Offre introuvable.", code="plan_not_found")
    if plan.is_free and period_days:
        raise DomainError("L'offre gratuite n'a pas d'échéance.", code="free_plan_no_period")

    now = timezone.now()
    current = get_live_subscription(org)
    Subscription.objects.filter(organization=org, status__in=LIVE_STATUSES).update(
        status=Subscription.Status.CANCELLED, cancelled_at=now)
    end = now + timedelta(days=period_days) if period_days else _period_end(plan, now)
    sub = Subscription.objects.create(organization=org, plan=plan, status=Subscription.Status.ACTIVE, starts_at=now,
                                      current_period_start=now, current_period_end=end,
                                      external_reference=f"platform:{actor.user_id}")
    deactivated = reconcile_entitlements(org, actor=actor.user, request=request)
    _audit("platform.subscription.assigned", actor, organization=org, resource_type="subscription",
           resource_id=sub.id, request=request,
           metadata={"reason": reason, "from": current.plan.code if current else None, "to": plan.code,
                     "period_end": end.isoformat() if end else None, "modules_deactivated": deactivated})
    publish("subscription.changed", {"subscription_id": str(sub.id), "plan": plan.code}, organization_id=org.id)
    _notify_org_admins(org, "Offre mise à jour", f"Votre organisation bénéficie désormais de l'offre {plan.name}.")
    return sub


# --------------------------------------------------------------------------- #
# Utilisateurs
# --------------------------------------------------------------------------- #
@transaction.atomic
def set_user_active(actor: PlatformStaff, user_id, *, active: bool, reason: str, request=None):
    """
    Désactive / réactive un compte dans ULB (toutes ses requêtes sont refusées).
    Le compte Clerk n'est pas supprimé : la réactivation reste possible.
    """
    from apps.identity.models import User

    user = User.objects.select_for_update().filter(id=user_id).first()
    if user is None:
        raise NotFoundError("Utilisateur introuvable.", code="user_not_found")
    if user.pk == actor.user_id:
        raise ForbiddenError("Vous ne pouvez pas modifier votre propre compte ici.", code="self_account_change")
    if user.is_active == active:
        raise ConflictError("Ce compte est déjà dans cet état.", code="user_state_unchanged")

    target_staff = PlatformStaff.objects.select_for_update().filter(user=user, is_active=True).first()
    if target_staff:
        _assert_can_manage(actor, target_staff.role)
        if not active and target_staff.role == catalog.OWNER and _active_owner_count() <= 1:
            raise ConflictError("La plateforme doit conserver au moins un Propriétaire.",
                                code="last_platform_owner")

    user.is_active = active
    user.save(update_fields=["is_active", "updated_at"])
    _audit("platform.user.reactivated" if active else "platform.user.deactivated", actor, resource_type="user",
           resource_id=user.id, metadata={"reason": reason, "email": user.email}, request=request)
    return user


# --------------------------------------------------------------------------- #
# Tableau de bord
# --------------------------------------------------------------------------- #
def overview() -> dict:
    from apps.identity.models import User
    from apps.organizations.models import Organization
    from apps.subscriptions.models import LIVE_STATUSES, Subscription

    since = timezone.now() - timedelta(days=30)
    org_status = dict(Organization.objects.values_list("status").annotate(n=Count("id")))
    plans = (Subscription.objects.filter(status__in=LIVE_STATUSES)
             .values("plan__code", "plan__name").annotate(n=Count("id")).order_by("-n"))
    return {
        "organizations": {
            "total": sum(org_status.values()),
            "active": org_status.get(Organization.Status.ACTIVE, 0),
            "suspended": org_status.get(Organization.Status.SUSPENDED, 0),
            "deactivated": org_status.get(Organization.Status.DEACTIVATED, 0),
            "created_last_30_days": Organization.objects.filter(created_at__gte=since).count(),
        },
        "users": {
            "total": User.objects.filter(clerk_user_id__isnull=False).count(),
            "active": User.objects.filter(clerk_user_id__isnull=False, is_active=True).count(),
            "mfa_enabled": User.objects.filter(clerk_user_id__isnull=False, mfa_enabled=True).count(),
            "created_last_30_days": User.objects.filter(clerk_user_id__isnull=False, created_at__gte=since).count(),
        },
        "subscriptions_by_plan": [{"code": p["plan__code"], "name": p["plan__name"], "count": p["n"]} for p in plans],
        "staff": PlatformStaff.objects.filter(is_active=True).count(),
    }
