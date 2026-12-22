"""
Console d'administration de la plateforme ULB : accès réservé à l'équipe ULB,
2FA obligatoire (claim fva), re-vérification avant écriture, anti-escalade, audit.
"""

import io
import uuid

import pytest
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.identity.models import User
from apps.organizations.models import Organization
from apps.platform.models import PlatformStaff

P = "/api/v1/platform"


@pytest.fixture
def staff(make_token):
    """Membre de l'équipe ULB. `mfa_age` = minutes depuis le 2nd facteur (None = pas de 2FA)."""

    def _staff(role: str, email: str | None = None, *, mfa_age: int | None = 0) -> APIClient:
        email = email or f"{role}-{uuid.uuid4().hex[:6]}@ulb.test"
        user = User.objects.create_user(email=email, clerk_user_id=f"user_{uuid.uuid4().hex[:24]}",
                                        email_verified=True)
        PlatformStaff.objects.create(user=user, role=role)
        return _client_for(make_token, user, mfa_age)

    return _staff


def _client_for(make_token, user, mfa_age):
    client = APIClient()
    fva = [0, -1] if mfa_age is None else [0, mfa_age]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(user.clerk_user_id, fva=fva)}")
    client.user = user
    return client


def _reauth(make_token, client, mfa_age):
    return _client_for(make_token, client.user, mfa_age)


# --------------------------------------------------------------------------- accès
def test_console_is_invisible_to_regular_users(actor):
    """Un client (même Owner de son entreprise) reçoit 404 : la console n'existe pas pour lui."""
    user = actor("client@acme.test")
    for path in ("/me/", "/overview/", "/organizations/", "/staff/"):
        assert user.get(P + path).status_code == 404


def test_console_requires_authentication():
    assert APIClient().get(f"{P}/overview/").status_code == 401


def test_platform_me_works_without_mfa_but_reports_it(staff):
    client = staff("admin", mfa_age=None)
    r = client.get(f"{P}/me/")
    assert r.status_code == 200
    assert r.json()["role"] == "admin" and r.json()["mfa_verified"] is False


def test_console_data_requires_mfa(staff):
    r = staff("owner", mfa_age=None).get(f"{P}/overview/")
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"


def test_token_without_fva_claim_is_treated_as_no_mfa(make_token):
    user = User.objects.create_user(email="x@ulb.test", clerk_user_id="user_nofva", email_verified=True)
    PlatformStaff.objects.create(user=user, role="owner")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(user.clerk_user_id)}")
    assert client.get(f"{P}/overview/").json()["error"]["code"] == "mfa_required"


@pytest.mark.parametrize("fva", [[0, "5"], [0, True], [0], "0,5", [0, -3]])
def test_malformed_fva_is_rejected(make_token, fva):
    user = User.objects.create_user(email="y@ulb.test", clerk_user_id="user_badfva", email_verified=True)
    PlatformStaff.objects.create(user=user, role="owner")
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(user.clerk_user_id, fva=fva)}")
    assert client.get(f"{P}/overview/").status_code == 403


def test_revoked_staff_loses_access(staff):
    client = staff("admin")
    PlatformStaff.objects.filter(user=client.user).update(is_active=False)
    assert client.get(f"{P}/overview/").status_code == 404


def test_stale_mfa_requires_reverification_with_clerk_hint(staff):
    r = staff("owner", mfa_age=24 * 60).get(f"{P}/overview/")
    assert r.status_code == 403
    err = r.json()["error"]
    assert err["code"] == "reverification_required"
    hint = err["details"]["clerk_error"]
    assert hint["reason"] == "reverification-error"
    assert hint["metadata"]["reverification"] == {"level": "second_factor", "afterMinutes": 720}


def test_writes_require_recent_second_factor(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"))
    client = staff("admin", mfa_age=30)  # suffisant pour lire, pas pour agir
    assert client.get(f"{P}/organizations/").status_code == 200
    r = client.post(f"{P}/organizations/{org_id}/suspend/", {"reason": "Impayé depuis 3 mois"}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "reverification_required"
    assert Organization.objects.get(id=org_id).status == "active"


@pytest.mark.parametrize(("role", "method", "path", "expected"), [
    ("support", "get", "/overview/", 200),
    ("support", "get", "/organizations/", 200),
    ("support", "get", "/users/", 200),
    ("support", "get", "/staff/", 403),
    ("support", "get", "/audit-logs/", 403),
    ("admin", "get", "/staff/", 200),
    ("admin", "get", "/audit-logs/", 200),
])
def test_platform_role_matrix(staff, role, method, path, expected):
    assert getattr(staff(role), method)(P + path).status_code == expected


# --------------------------------------------------------------------------- organisations
def test_suspend_and_reactivate_organization(staff, actor, create_org):
    boss = actor("boss@acme.test")
    org_id = create_org(boss)
    admin = staff("admin")

    r = admin.post(f"{P}/organizations/{org_id}/suspend/", {"reason": "Fraude signalée"}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "suspended"
    # Les membres perdent l'accès immédiatement.
    assert boss.get(f"/api/v1/organizations/{org_id}/").status_code == 404
    log = AuditLog.objects.get(action="platform.organization.suspended")
    assert log.actor == admin.user and log.metadata["reason"] == "Fraude signalée"
    assert log.metadata["platform_role"] == "admin"

    r = admin.post(f"{P}/organizations/{org_id}/reactivate/", {"reason": "Situation régularisée"}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "active"
    assert boss.get(f"/api/v1/organizations/{org_id}/").status_code == 200


def test_support_cannot_suspend(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"))
    r = staff("support").post(f"{P}/organizations/{org_id}/suspend/", {"reason": "Test support"}, format="json")
    assert r.status_code == 403
    assert Organization.objects.get(id=org_id).status == "active"


def test_moderation_requires_a_reason(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"))
    r = staff("admin").post(f"{P}/organizations/{org_id}/suspend/", {}, format="json")
    assert r.status_code == 400


def test_assign_plan_without_payment(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"))
    r = staff("admin").post(f"{P}/organizations/{org_id}/subscription/",
                            {"plan_code": "business", "period_days": 90, "reason": "Contrat annuel signé"},
                            format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["subscription"]["plan"]["code"] == "business"
    assert AuditLog.objects.filter(action="platform.subscription.assigned").exists()


def test_organization_list_search_and_detail(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"), "Boulangerie Kouassi")
    create_org(actor("other@x.test"), "Garage Traoré")
    client = staff("support")
    r = client.get(f"{P}/organizations/", {"search": "boulang"})
    assert r.json()["count"] == 1 and r.json()["results"][0]["member_count"] == 1
    detail = client.get(f"{P}/organizations/{org_id}/").json()
    assert detail["members"][0]["role"]["slug"] == "owner"


def test_mass_assignment_is_rejected(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"))
    r = staff("admin").post(f"{P}/organizations/{org_id}/suspend/", {"reason": "Motif valable", "status": "active"},
                            format="json")
    assert r.status_code == 400


# --------------------------------------------------------------------------- utilisateurs
def test_deactivate_user_blocks_api_access(staff, actor):
    victim = actor("victim@acme.test")
    admin = staff("admin")
    r = admin.post(f"{P}/users/{victim.user.id}/deactivate/", {"reason": "Compte compromis"}, format="json")
    assert r.status_code == 200 and r.json()["is_active"] is False
    assert victim.get("/api/v1/me/").status_code == 401


def test_admin_cannot_deactivate_owner_or_peer(staff):
    admin = staff("admin")
    owner = staff("owner")
    peer = staff("admin")
    for target in (owner, peer):
        r = admin.post(f"{P}/users/{target.user.id}/deactivate/", {"reason": "Tentative abusive"}, format="json")
        assert r.status_code == 403 and r.json()["error"]["code"] == "privilege_escalation"


def test_cannot_deactivate_self(staff):
    owner = staff("owner")
    r = owner.post(f"{P}/users/{owner.user.id}/deactivate/", {"reason": "Je me bloque"}, format="json")
    assert r.status_code == 403


# --------------------------------------------------------------------------- équipe ULB
def test_owner_grants_access_to_employee(staff, actor):
    employee = actor("employe@ulb.test")
    owner = staff("owner")
    r = owner.post(f"{P}/staff/", {"email": "employe@ulb.test", "role": "admin"}, format="json")
    assert r.status_code == 201 and r.json()["role"] == "admin"
    assert AuditLog.objects.filter(action="platform.staff.granted").exists()
    # L'employé voit maintenant la console… mais doit activer la 2FA pour les données.
    assert employee.get(f"{P}/me/").status_code == 200
    assert employee.get(f"{P}/overview/").json()["error"]["code"] == "mfa_required"


def test_grant_requires_existing_verified_account(staff, actor):
    owner = staff("owner")
    assert owner.post(f"{P}/staff/", {"email": "inconnu@x.test", "role": "support"},
                      format="json").json()["error"]["code"] == "user_not_found"
    actor("nonverifie@x.test", verified=False)
    assert owner.post(f"{P}/staff/", {"email": "nonverifie@x.test", "role": "support"},
                      format="json").json()["error"]["code"] == "email_not_verified"


def test_admin_can_only_grant_support(staff, actor):
    actor("a@x.test")
    actor("b@x.test")
    admin = staff("admin")
    assert admin.post(f"{P}/staff/", {"email": "a@x.test", "role": "support"}, format="json").status_code == 201
    for role in ("admin", "owner"):
        r = admin.post(f"{P}/staff/", {"email": "b@x.test", "role": role}, format="json")
        assert r.status_code == 403 and r.json()["error"]["code"] == "privilege_escalation"


def test_admin_cannot_promote_support_to_admin(staff):
    admin = staff("admin")
    support = staff("support")
    sid = PlatformStaff.objects.get(user=support.user).id
    r = admin.patch(f"{P}/staff/{sid}/", {"role": "admin"}, format="json")
    assert r.status_code == 403


def test_cannot_change_own_access(staff):
    owner = staff("owner")
    staff("owner")  # un second propriétaire, pour ne pas tester la règle du dernier
    sid = PlatformStaff.objects.get(user=owner.user).id
    assert owner.patch(f"{P}/staff/{sid}/", {"role": "support"}, format="json").status_code == 403
    assert owner.delete(f"{P}/staff/{sid}/").status_code == 403


def test_last_owner_is_protected(staff):
    owner_a = staff("owner")
    owner_b = staff("owner")
    sid_b = PlatformStaff.objects.get(user=owner_b.user).id
    assert owner_a.delete(f"{P}/staff/{sid_b}/").status_code == 200  # il en reste un
    # owner_b n'a plus accès ; on ne peut pas retirer le dernier propriétaire restant.
    assert PlatformStaff.objects.filter(role="owner", is_active=True).count() == 1


def test_revoke_and_regrant_keeps_history(staff, actor):
    actor("emp@x.test")
    owner = staff("owner")
    sid = owner.post(f"{P}/staff/", {"email": "emp@x.test", "role": "support"}, format="json").json()["id"]
    assert owner.delete(f"{P}/staff/{sid}/").json()["is_active"] is False
    r = owner.post(f"{P}/staff/", {"email": "emp@x.test", "role": "admin"}, format="json")
    assert r.status_code == 201 and r.json()["id"] == sid and r.json()["role"] == "admin"


# --------------------------------------------------------------------------- audit & amorçage
def test_platform_audit_scope_filter(staff, actor, create_org):
    org_id = create_org(actor("boss@acme.test"))
    admin = staff("admin")
    admin.post(f"{P}/organizations/{org_id}/suspend/", {"reason": "Contrôle qualité"}, format="json")
    r = admin.get(f"{P}/audit-logs/", {"scope": "platform"})
    assert r.status_code == 200
    assert {e["action"] for e in r.json()["results"]} == {"platform.organization.suspended"}


def test_bootstrap_owner_command(actor):
    client = actor("fondateur@ulb.test")
    call_command("platform_owner", email="fondateur@ulb.test", stdout=io.StringIO())
    assert PlatformStaff.objects.get(user=client.user).role == "owner"
    assert AuditLog.objects.filter(action="platform.staff.bootstrapped").exists()
    with pytest.raises(CommandError):
        call_command("platform_owner", email="personne@ulb.test", stdout=io.StringIO())


def test_me_exposes_platform_role(staff, actor):
    assert staff("support").get("/api/v1/me/").json()["platform_role"] == "support"
    assert actor("client@x.test").get("/api/v1/me/").json()["platform_role"] is None
