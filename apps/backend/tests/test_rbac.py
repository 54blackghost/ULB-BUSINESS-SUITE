"""RBAC : permissions par rôle et prévention de l'escalade de privilèges."""

import pytest

from apps.access.models import Role
from apps.access.services import get_system_role
from apps.organizations.models import Membership


@pytest.fixture
def org(actor, create_org):
    owner = actor("owner@acme.test")
    return owner, create_org(owner)


def _role_id(slug):
    return str(get_system_role(slug).id)


@pytest.mark.parametrize(("role", "method", "path", "expected"), [
    ("employee", "get", "members/", 403),
    ("employee", "get", "", 200),
    ("employee", "get", "audit-logs/", 403),
    ("employee", "get", "subscription/", 403),
    ("sales", "get", "members/", 200),
    ("sales", "post", "members/invite/", 403),
    ("accountant", "get", "subscription/invoices/", 200),
    ("accountant", "post", "modules/billfx/activate/", 403),
    ("manager", "patch", "", 403),
    ("admin", "patch", "", 200),
    ("admin", "delete", "", 403),
])
def test_role_permission_matrix(org, actor, add_member, role, method, path, expected):
    _, org_id = org
    member = actor(f"{role}@acme.test")
    add_member(org_id, member, role)
    body = {"name": "Nouveau nom"} if method == "patch" else {}
    response = getattr(member, method)(f"/api/v1/organizations/{org_id}/{path}", body, format="json")
    assert response.status_code == expected, response.content


def test_admin_cannot_grant_owner_role(org, actor, add_member):
    _, org_id = org
    admin = actor("admin@acme.test")
    add_member(org_id, admin, "admin")
    r = admin.post(f"/api/v1/organizations/{org_id}/members/invite/",
                   {"email": "new@acme.test", "role_id": _role_id("owner")}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "owner_only"


def test_manager_cannot_invite_admin(org, actor, add_member):
    _, org_id = org
    manager = actor("manager@acme.test")
    add_member(org_id, manager, "manager")
    r = manager.post(f"/api/v1/organizations/{org_id}/members/invite/",
                     {"email": "new@acme.test", "role_id": _role_id("admin")}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "privilege_escalation"


def test_admin_cannot_demote_owner(org, actor, add_member):
    owner, org_id = org
    admin = actor("admin@acme.test")
    add_member(org_id, admin, "admin")
    owner_m = Membership.objects.get(organization_id=org_id, user=owner.user)
    r = admin.patch(f"/api/v1/organizations/{org_id}/members/{owner_m.id}/", {"role_id": _role_id("employee")},
                    format="json")
    assert r.status_code == 403


def test_cannot_change_own_role(org):
    owner, org_id = org
    m = Membership.objects.get(organization_id=org_id, user=owner.user)
    r = owner.patch(f"/api/v1/organizations/{org_id}/members/{m.id}/", {"role_id": _role_id("employee")},
                    format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "self_role_change"


def test_last_owner_cannot_leave(org):
    owner, org_id = org
    m = Membership.objects.get(organization_id=org_id, user=owner.user)
    r = owner.delete(f"/api/v1/organizations/{org_id}/members/{m.id}/")
    assert r.status_code == 409 and r.json()["error"]["code"] == "last_owner"


def test_employee_can_leave_but_not_remove_others(org, actor, add_member):
    owner, org_id = org
    e1, e2 = actor("e1@acme.test"), actor("e2@acme.test")
    m1, m2 = add_member(org_id, e1, "employee"), add_member(org_id, e2, "employee")
    assert e1.delete(f"/api/v1/organizations/{org_id}/members/{m2.id}/").status_code == 403
    assert e1.delete(f"/api/v1/organizations/{org_id}/members/{m1.id}/").status_code == 204


def test_owner_can_change_role_and_member_is_notified(org, actor, add_member):
    owner, org_id = org
    emp = actor("emp@acme.test")
    m = add_member(org_id, emp, "employee")
    r = owner.patch(f"/api/v1/organizations/{org_id}/members/{m.id}/", {"role_id": _role_id("sales")}, format="json")
    assert r.status_code == 200 and r.json()["role"]["slug"] == "sales"
    assert emp.get("/api/v1/notifications/").json()["unread_count"] == 1


def test_custom_role_cannot_exceed_creator_permissions(org, actor, add_member):
    owner, org_id = org
    manager = actor("manager@acme.test")
    # Le manager n'a pas roles.manage : on lui crée un rôle personnalisé qui l'a, sans billing.
    custom = Role.objects.create(organization_id=org_id, name="Chef", slug="chef")
    custom.permissions.set(get_system_role("manager").permissions.all())
    from apps.access.models import Permission
    custom.permissions.add(Permission.objects.get(codename="roles.manage"))
    Membership.objects.create(organization_id=org_id, user=manager.user, role=custom)

    r = manager.post(f"/api/v1/organizations/{org_id}/roles/",
                     {"name": "Finance", "permissions": ["billing.manage"]}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "privilege_escalation"
    r = manager.post(f"/api/v1/organizations/{org_id}/roles/",
                     {"name": "Lecture", "permissions": ["members.view"]}, format="json")
    assert r.status_code == 201


def test_system_roles_are_immutable(org):
    owner, org_id = org
    r = owner.patch(f"/api/v1/organizations/{org_id}/roles/{_role_id('employee')}/", {"name": "x"}, format="json")
    assert r.status_code == 404  # un rôle système n'appartient à aucune organisation


def test_custom_role_of_other_org_cannot_be_assigned(org, actor, create_org):
    owner, org_id = org
    other = actor("other@else.test")
    other_org = create_org(other, "Autre")
    r = other.post(f"/api/v1/organizations/{other_org}/roles/", {"name": "Spy", "permissions": []}, format="json")
    foreign_role = r.json()["id"]
    r = owner.post(f"/api/v1/organizations/{org_id}/members/invite/",
                   {"email": "x@acme.test", "role_id": foreign_role}, format="json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "role_not_found"
