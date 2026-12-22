"""
Services du domaine Organizations.

Toutes les règles métier vivent ici (jamais dans les vues) :
- création d'organisation (l'auteur devient Owner, abonnement par défaut) ;
- invitations : token aléatoire 256 bits, seul son SHA-256 est stocké, expiration,
  liaison à l'email vérifié de l'invité ;
- gestion des membres avec protections : pas d'escalade de privilèges,
  pas d'auto-modification de rôle, jamais d'organisation sans Owner ;
- limite de sièges selon l'abonnement.
"""

from __future__ import annotations

import hashlib
import logging
import secrets

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import get_random_string
from django.utils.text import slugify

from apps.access import catalog
from apps.access.services import assert_can_grant, get_assignable_role, get_system_role, is_owner
from apps.audit.services import record
from apps.events.publisher import publish
from apps.notifications.services import notify
from apps.subscriptions.services import get_limit, start_default_subscription
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from .models import Invitation, Membership, Organization

logger = logging.getLogger("ulb.organizations")


# --------------------------------------------------------------------------- #
# Organisations
# --------------------------------------------------------------------------- #
def _unique_slug(name: str) -> str:
    base = slugify(name)[:60] or "organisation"
    slug = base
    while Organization.objects.filter(slug=slug).exists():
        slug = f"{base}-{get_random_string(6, 'abcdefghijklmnopqrstuvwxyz0123456789')}"
    return slug


@transaction.atomic
def create_organization(user, data: dict, request=None) -> Organization:
    owned = Membership.objects.filter(user=user, role__slug=catalog.OWNER_ROLE_SLUG, role__is_system=True,
                                      status=Membership.Status.ACTIVE).count()
    if owned >= settings.MAX_ORGANIZATIONS_PER_USER:
        raise ConflictError("Nombre maximal d'organisations atteint.", code="organization_limit_reached")

    # La politique 2FA se règle après la création, avec ses garde-fous (voir update_organization).
    data = {k: v for k, v in data.items() if k != "require_mfa"}
    org = Organization(created_by=user, slug=_unique_slug(data["name"]), **data)
    org.full_clean()
    org.save()
    Membership.objects.create(organization=org, user=user, role=get_system_role(catalog.OWNER_ROLE_SLUG))
    start_default_subscription(org)

    record("organization.created", actor=user, organization=org, resource_type="organization", resource_id=org.id,
           metadata={"name": org.name}, request=request)
    publish("organization.created", {"organization_id": str(org.id), "created_by": str(user.id)},
            organization_id=org.id)
    return org


def _assert_can_change_mfa_policy(actor_membership, *, enable: bool, request) -> None:
    """
    Politique 2FA de l'organisation :
    - réservée aux Owners (elle peut couper l'accès de tous les membres) ;
    - l'activer exige que l'acteur ait lui-même la 2FA (sinon il s'enfermerait dehors) ;
    - la désactiver affaiblit la sécurité : re-vérification récente du second facteur exigée.
    """
    from apps.identity import mfa

    if not is_owner(actor_membership):
        raise ForbiddenError("Seul un Owner peut modifier la politique de double authentification.",
                             code="owner_only")
    if request is None:
        raise ForbiddenError(code="permission_denied")
    if enable:
        mfa.require_mfa(request, "Activez d'abord la double authentification sur votre propre compte.")
    else:
        mfa.require_recent_mfa(request, settings.MFA_REVERIFY_MINUTES)


@transaction.atomic
def update_organization(actor_membership, data: dict, request=None) -> Organization:
    org = actor_membership.organization
    if "require_mfa" in data and data["require_mfa"] != org.require_mfa:
        _assert_can_change_mfa_policy(actor_membership, enable=data["require_mfa"], request=request)
    changes = {}
    for field, value in data.items():
        old = getattr(org, field)
        if old != value:
            changes[field] = [old, value]
            setattr(org, field, value)
    if changes:
        org.full_clean()
        org.save()
        record("organization.updated", actor=actor_membership.user, organization=org, resource_type="organization",
               resource_id=org.id, metadata={"changes": changes}, request=request)
    return org


@transaction.atomic
def deactivate_organization(actor_membership, confirm_slug: str, request=None) -> Organization:
    """
    Suppression contrôlée : désactivation (les données sont conservées pour les
    obligations légales ; la purge définitive relèvera d'une procédure dédiée).
    """
    org = actor_membership.organization
    if not is_owner(actor_membership):
        raise ForbiddenError("Seul un Owner peut désactiver l'organisation.", code="owner_only")
    if confirm_slug != org.slug:
        raise DomainError("La confirmation ne correspond pas à l'identifiant de l'organisation.",
                          code="confirmation_mismatch")
    org.status = Organization.Status.DEACTIVATED
    org.deactivated_at = timezone.now()
    org.save(update_fields=["status", "deactivated_at", "updated_at"])
    Invitation.objects.filter(organization=org, status=Invitation.Status.PENDING).update(
        status=Invitation.Status.REVOKED)
    record("organization.deactivated", actor=actor_membership.user, organization=org,
           resource_type="organization", resource_id=org.id, request=request)
    publish("organization.deactivated", {"organization_id": str(org.id)}, organization_id=org.id)
    return org


# --------------------------------------------------------------------------- #
# Sièges
# --------------------------------------------------------------------------- #
def seats_used(organization) -> int:
    members = Membership.objects.filter(organization=organization, status=Membership.Status.ACTIVE).count()
    pending = Invitation.objects.filter(organization=organization, status=Invitation.Status.PENDING,
                                        expires_at__gt=timezone.now()).count()
    return members + pending


def _assert_seat_available(organization) -> None:
    max_users = get_limit(organization, "max_users")
    if max_users is not None and seats_used(organization) >= max_users:
        raise ConflictError("Limite d'utilisateurs de votre offre atteinte.", code="seat_limit_reached",
                            details={"max_users": max_users})


# --------------------------------------------------------------------------- #
# Invitations
# --------------------------------------------------------------------------- #
def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_token() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)  # 256 bits d'entropie
    return token, _hash_token(token)


def _send_invitation_email(invitation_id, raw_token: str) -> None:
    invitation = Invitation.objects.select_related("organization", "invited_by").get(id=invitation_id)
    # Le token est placé dans le fragment (#) : il n'est jamais envoyé aux serveurs
    # (ni logs d'accès, ni en-tête Referer).
    link = f"{settings.FRONTEND_URL.rstrip('/')}/invitations/accept#token={raw_token}"
    inviter = invitation.invited_by.full_name if invitation.invited_by else "Un administrateur"
    send_mail(
        subject=f"Invitation à rejoindre {invitation.organization.name} sur ULB Business Suite",
        message=(f"{inviter} vous invite à rejoindre {invitation.organization.name}.\n\n"
                 f"Acceptez l'invitation (valable jusqu'au {invitation.expires_at:%d/%m/%Y}) :\n{link}\n\n"
                 "Si vous n'attendiez pas cette invitation, ignorez ce message."),
        from_email=settings.DEFAULT_FROM_EMAIL,
        recipient_list=[invitation.email],
        fail_silently=False,
    )


@transaction.atomic
def invite_member(actor_membership, *, email: str, role_id, request=None) -> Invitation:
    org = actor_membership.organization
    email = email.strip().lower()
    role = get_assignable_role(org, role_id)
    assert_can_grant(actor_membership, role)

    Organization.objects.select_for_update().get(pk=org.pk)  # sérialise les invitations concurrentes
    if Membership.objects.filter(organization=org, user__email=email, status=Membership.Status.ACTIVE).exists():
        raise ConflictError("Cette personne est déjà membre.", code="already_member")
    # Les invitations expirées ne bloquent plus l'email.
    Invitation.objects.filter(organization=org, email=email, status=Invitation.Status.PENDING,
                              expires_at__lte=timezone.now()).update(status=Invitation.Status.EXPIRED)
    if Invitation.objects.filter(organization=org, email=email, status=Invitation.Status.PENDING).exists():
        raise ConflictError("Une invitation est déjà en attente pour cet email.", code="invitation_pending")
    _assert_seat_available(org)

    raw, hashed = _new_token()
    invitation = Invitation.objects.create(organization=org, email=email, role=role, token_hash=hashed,
                                           expires_at=timezone.now() + settings.INVITATION_TTL,
                                           invited_by=actor_membership.user)
    transaction.on_commit(lambda: _send_invitation_email(invitation.id, raw))
    record("member.invited", actor=actor_membership.user, organization=org, resource_type="invitation",
           resource_id=invitation.id, metadata={"email": email, "role": role.slug}, request=request)
    publish("member.invited", {"invitation_id": str(invitation.id)}, organization_id=org.id)
    return invitation


def _get_manageable_invitation(actor_membership, invitation_id) -> Invitation:
    invitation = (Invitation.objects.select_for_update().select_related("role")
                  .filter(id=invitation_id, organization=actor_membership.organization).first())
    if invitation is None:
        raise NotFoundError("Invitation introuvable.", code="invitation_not_found")
    if invitation.status != Invitation.Status.PENDING:
        raise ConflictError("Cette invitation n'est plus en attente.", code="invitation_not_pending")
    return invitation


@transaction.atomic
def resend_invitation(actor_membership, invitation_id, request=None) -> Invitation:
    invitation = _get_manageable_invitation(actor_membership, invitation_id)
    assert_can_grant(actor_membership, invitation.role)
    if invitation.send_count >= 5:
        raise ConflictError("Nombre maximal de renvois atteint.", code="resend_limit_reached")
    raw, hashed = _new_token()  # l'ancien lien devient invalide
    invitation.token_hash = hashed
    invitation.expires_at = timezone.now() + settings.INVITATION_TTL
    invitation.send_count += 1
    invitation.save(update_fields=["token_hash", "expires_at", "send_count"])
    transaction.on_commit(lambda: _send_invitation_email(invitation.id, raw))
    record("invitation.resent", actor=actor_membership.user, organization=invitation.organization,
           resource_type="invitation", resource_id=invitation.id, request=request)
    return invitation


@transaction.atomic
def revoke_invitation(actor_membership, invitation_id, request=None) -> Invitation:
    invitation = _get_manageable_invitation(actor_membership, invitation_id)
    invitation.status = Invitation.Status.REVOKED
    invitation.save(update_fields=["status"])
    record("invitation.revoked", actor=actor_membership.user, organization=invitation.organization,
           resource_type="invitation", resource_id=invitation.id, metadata={"email": invitation.email},
           request=request)
    return invitation


def _find_valid_invitation(raw_token: str, *, lock: bool = False) -> Invitation:
    qs = Invitation.objects.select_related("organization", "role", "invited_by")
    if lock:
        qs = qs.select_for_update()
    invitation = qs.filter(token_hash=_hash_token(raw_token)).first()
    # Même réponse pour « inexistante », « révoquée », « expirée » : pas d'oracle.
    if (invitation is None or invitation.status != Invitation.Status.PENDING
            or invitation.expires_at <= timezone.now()
            or invitation.organization.status != Organization.Status.ACTIVE):
        raise NotFoundError("Invitation invalide ou expirée.", code="invitation_invalid")
    return invitation


def preview_invitation(raw_token: str) -> Invitation:
    return _find_valid_invitation(raw_token)


@transaction.atomic
def accept_invitation(user, raw_token: str, request=None) -> Membership:
    invitation = _find_valid_invitation(raw_token, lock=True)
    org = invitation.organization

    # Le lien seul ne suffit pas : il faut être connecté avec l'email invité, vérifié par Clerk.
    if not user.email or not user.email_verified:
        raise ForbiddenError("Votre adresse email doit être vérifiée.", code="email_not_verified")
    if user.email.lower() != invitation.email.lower():
        raise ForbiddenError("Cette invitation a été envoyée à une autre adresse email.",
                             code="invitation_email_mismatch")

    membership = Membership.objects.select_for_update().filter(organization=org, user=user).first()
    if membership and membership.status == Membership.Status.ACTIVE:
        raise ConflictError("Vous êtes déjà membre de cette organisation.", code="already_member")
    if membership:
        membership.status = Membership.Status.ACTIVE
        membership.role = invitation.role
        membership.joined_at = timezone.now()
        membership.save()
    else:
        membership = Membership.objects.create(organization=org, user=user, role=invitation.role)

    invitation.status = Invitation.Status.ACCEPTED
    invitation.accepted_at = timezone.now()
    invitation.accepted_by = user
    invitation.save(update_fields=["status", "accepted_at", "accepted_by"])

    record("invitation.accepted", actor=user, organization=org, resource_type="membership",
           resource_id=membership.id, metadata={"role": invitation.role.slug}, request=request)
    if invitation.invited_by:
        notify(invitation.invited_by, "Invitation acceptée",
               f"{user.full_name or user.email} a rejoint {org.name}.", type="success", organization=org,
               link="/team")
    publish("member.joined", {"membership_id": str(membership.id)}, organization_id=org.id)
    return membership


# --------------------------------------------------------------------------- #
# Membres
# --------------------------------------------------------------------------- #
def _active_owner_count(organization) -> int:
    return Membership.objects.filter(organization=organization, status=Membership.Status.ACTIVE,
                                     role__slug=catalog.OWNER_ROLE_SLUG, role__is_system=True).count()


def _get_member(actor_membership, member_id) -> Membership:
    member = (Membership.objects.select_for_update().select_related("role", "user")
              .filter(id=member_id, organization=actor_membership.organization,
                      status__in=[Membership.Status.ACTIVE, Membership.Status.SUSPENDED]).first())
    if member is None:
        raise NotFoundError("Membre introuvable.", code="member_not_found")
    return member


@transaction.atomic
def change_member_role(actor_membership, member_id, role_id, request=None) -> Membership:
    member = _get_member(actor_membership, member_id)
    if member.id == actor_membership.id:
        raise ForbiddenError("Vous ne pouvez pas modifier votre propre rôle.", code="self_role_change")
    new_role = get_assignable_role(actor_membership.organization, role_id)
    # L'acteur doit dominer à la fois l'ancien et le nouveau rôle.
    assert_can_grant(actor_membership, member.role)
    assert_can_grant(actor_membership, new_role)
    if is_owner(member) and _active_owner_count(member.organization) <= 1:
        raise ConflictError("L'organisation doit conserver au moins un Owner.", code="last_owner")

    old_slug = member.role.slug
    member.role = new_role
    member.save(update_fields=["role", "updated_at"])
    record("member.role_changed", actor=actor_membership.user, organization=member.organization,
           resource_type="membership", resource_id=member.id, request=request,
           metadata={"user_id": str(member.user_id), "from": old_slug, "to": new_role.slug})
    notify(member.user, "Rôle modifié", f"Votre rôle dans {member.organization.name} est désormais {new_role.name}.",
           type="security", organization=member.organization)
    return member


@transaction.atomic
def remove_member(actor_membership, member_id, request=None) -> None:
    member = _get_member(actor_membership, member_id)
    leaving_self = member.id == actor_membership.id
    if not leaving_self:
        from apps.access.permissions import has_perm

        if not has_perm(actor_membership, "members.remove"):
            raise ForbiddenError(code="permission_denied")
        assert_can_grant(actor_membership, member.role)
    if is_owner(member) and _active_owner_count(member.organization) <= 1:
        raise ConflictError("L'organisation doit conserver au moins un Owner.", code="last_owner")

    member.status = Membership.Status.REMOVED
    member.save(update_fields=["status", "updated_at"])
    record("member.left" if leaving_self else "member.removed", actor=actor_membership.user,
           organization=member.organization, resource_type="membership", resource_id=member.id, request=request,
           metadata={"user_id": str(member.user_id)})
    publish("member.removed", {"membership_id": str(member.id)}, organization_id=member.organization_id)


def resolve_assignee(organization, user_id, *, permission: str | None = None):
    """
    Renvoie l'utilisateur à qui l'on veut attribuer une ressource (opportunité, conversation…).

    Garde-fou multi-tenant : la personne doit être membre ACTIF de cette organisation
    (et posséder `permission` si précisée). Sinon on refuserait d'assigner des données
    d'une entreprise à quelqu'un d'extérieur.
    """
    membership = (Membership.objects.select_related("user", "role")
                  .filter(organization=organization, user_id=user_id, status=Membership.Status.ACTIVE).first())
    if membership is None:
        raise DomainError("La personne choisie n'est pas membre de l'organisation.", code="assignee_invalid")
    if permission and permission not in membership.role.permission_codenames():
        raise DomainError("La personne choisie n'a pas accès à ce logiciel.", code="assignee_no_access")
    return membership.user


def members_with_permission(organization, permission: str) -> list:
    """Utilisateurs actifs de l'organisation dont le rôle possède `permission` (listes d'assignation)."""
    memberships = (Membership.objects.select_related("user", "role").prefetch_related("role__permissions")
                   .filter(organization=organization, status=Membership.Status.ACTIVE).order_by("user__first_name"))
    return [m.user for m in memberships if permission in m.role.permission_codenames()]
