"""
Services RBAC.

Règle anti-escalade de privilèges (appliquée partout) :
un acteur ne peut JAMAIS accorder, via un rôle, une permission qu'il ne possède pas
lui-même ; et seul un Owner peut attribuer le rôle Owner.
"""

from __future__ import annotations

from django.db import transaction
from django.utils.text import slugify

from apps.audit.services import record
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from . import catalog
from .models import Permission, Role, RolePermission


@transaction.atomic
def sync_catalog() -> dict:
    """Synchronise permissions et rôles système avec catalog.py (idempotent)."""
    perms = {}
    for codename, name, module in catalog.PERMISSIONS:
        perm, _ = Permission.objects.update_or_create(codename=codename, defaults={"name": name, "module": module})
        perms[codename] = perm

    for spec in catalog.SYSTEM_ROLES:
        role, _ = Role.objects.update_or_create(
            organization=None, slug=spec["slug"],
            defaults={"name": spec["name"], "description": spec["description"], "rank": spec["rank"],
                      "is_system": True},
        )
        wanted = {perms[c].id for c in spec["permissions"]}
        RolePermission.objects.filter(role=role).exclude(permission_id__in=wanted).delete()
        existing = set(RolePermission.objects.filter(role=role).values_list("permission_id", flat=True))
        RolePermission.objects.bulk_create([RolePermission(role=role, permission_id=p) for p in wanted - existing])
    return {"permissions": len(perms), "roles": len(catalog.SYSTEM_ROLES)}


def get_system_role(slug: str) -> Role:
    return Role.objects.get(organization__isnull=True, slug=slug)


def roles_for_organization(organization):
    from django.db.models import Q

    return Role.objects.filter(Q(organization__isnull=True) | Q(organization=organization)).prefetch_related(
        "permissions")


def get_assignable_role(organization, role_id) -> Role:
    """Un rôle n'est utilisable dans une organisation que s'il est système ou lui appartient."""
    role = roles_for_organization(organization).filter(id=role_id).first()
    if role is None:
        raise NotFoundError("Rôle introuvable.", code="role_not_found")
    return role


def is_owner(membership) -> bool:
    return membership.role.is_system and membership.role.slug == catalog.OWNER_ROLE_SLUG


def assert_can_grant(actor_membership, role: Role) -> None:
    if role.is_system and role.slug == catalog.OWNER_ROLE_SLUG and not is_owner(actor_membership):
        raise ForbiddenError("Seul un Owner peut attribuer le rôle Owner.", code="owner_only")
    missing = role.permission_codenames() - actor_membership.role.permission_codenames()
    if missing:
        raise ForbiddenError("Ce rôle contient des permissions que vous ne possédez pas.",
                             code="privilege_escalation", details={"missing": sorted(missing)})


def _resolve_permissions(actor_membership, codenames: list[str]) -> list[Permission]:
    codenames = sorted(set(codenames))
    perms = list(Permission.objects.filter(codename__in=codenames))
    unknown = set(codenames) - {p.codename for p in perms}
    if unknown:
        raise DomainError("Permissions inconnues.", code="unknown_permissions", details={"unknown": sorted(unknown)})
    missing = set(codenames) - actor_membership.role.permission_codenames()
    if missing:
        raise ForbiddenError("Vous ne pouvez pas accorder des permissions que vous ne possédez pas.",
                             code="privilege_escalation", details={"missing": sorted(missing)})
    return perms


@transaction.atomic
def create_custom_role(actor_membership, *, name: str, description: str, permissions: list[str], request=None) -> Role:
    org = actor_membership.organization
    perms = _resolve_permissions(actor_membership, permissions)
    base_slug = slugify(name)[:80] or "role"
    if base_slug in {r["slug"] for r in catalog.SYSTEM_ROLES}:
        base_slug = f"custom-{base_slug}"
    if Role.objects.filter(organization=org, slug=base_slug).exists():
        raise ConflictError("Un rôle portant ce nom existe déjà.", code="role_exists")
    role = Role.objects.create(organization=org, name=name, slug=base_slug, description=description)
    role.permissions.set(perms)
    record("role.created", actor=actor_membership.user, organization=org, resource_type="role", resource_id=role.id,
           metadata={"name": name, "permissions": [p.codename for p in perms]}, request=request)
    return role


@transaction.atomic
def update_custom_role(actor_membership, role: Role, *, name=None, description=None, permissions=None,
                       request=None) -> Role:
    if role.is_system or role.organization_id != actor_membership.organization_id:
        raise ForbiddenError("Les rôles système ne sont pas modifiables.", code="system_role_immutable")
    # Empêche de dégrader un rôle plus puissant que soi.
    if role.permission_codenames() - actor_membership.role.permission_codenames():
        raise ForbiddenError("Ce rôle possède des permissions que vous n'avez pas.", code="privilege_escalation")
    changes = {}
    if name is not None and name != role.name:
        changes["name"] = [role.name, name]
        role.name = name
    if description is not None:
        role.description = description
    role.save()
    if permissions is not None:
        perms = _resolve_permissions(actor_membership, permissions)
        changes["permissions"] = [sorted(role.permission_codenames()), [p.codename for p in perms]]
        role.permissions.set(perms)
        role._codenames_cache = None
    record("role.updated", actor=actor_membership.user, organization=role.organization, resource_type="role",
           resource_id=role.id, metadata=changes, request=request)
    return role


@transaction.atomic
def delete_custom_role(actor_membership, role: Role, request=None) -> None:
    if role.is_system or role.organization_id != actor_membership.organization_id:
        raise ForbiddenError("Les rôles système ne sont pas supprimables.", code="system_role_immutable")
    if role.memberships.exists() or role.invitations.filter(status="pending").exists():
        raise ConflictError("Ce rôle est encore attribué.", code="role_in_use")
    record("role.deleted", actor=actor_membership.user, organization=role.organization, resource_type="role",
           resource_id=role.id, metadata={"name": role.name}, request=request)
    role.delete()
