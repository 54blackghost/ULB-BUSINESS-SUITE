"""Double authentification : preuve lue dans le token (claim fva), politique par organisation et globale."""

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.organizations.models import Organization


def _with_fva(make_token, client, fva):
    fresh = APIClient()
    fresh.credentials(HTTP_AUTHORIZATION=f"Bearer {make_token(client.user.clerk_user_id, fva=fva)}")
    fresh.user = client.user
    return fresh


def test_me_reports_session_mfa_state(actor, make_token):
    client = actor("a@acme.test")
    assert client.get("/api/v1/me/").json()["session_mfa_verified"] is False
    assert _with_fva(make_token, client, [3, 3]).get("/api/v1/me/").json()["session_mfa_verified"] is True


def test_mfa_confirm_returns_reverification_hint_then_succeeds(actor, make_token):
    client = actor("a@acme.test")
    # Session ouverte avant l'enrôlement (fva[1] = -1) : on demande le code, on ne bloque pas.
    never = _with_fva(make_token, client, [0, -1]).post("/api/v1/me/mfa/confirm/").json()["error"]
    assert never["code"] == "reverification_required" and never["details"]["clerk_error"]["reason"] == \
        "reverification-error"
    stale = _with_fva(make_token, client, [0, 60]).post("/api/v1/me/mfa/confirm/")
    assert stale.json()["error"]["code"] == "reverification_required"
    assert _with_fva(make_token, client, [0, 1]).post("/api/v1/me/mfa/confirm/").status_code == 200


def test_org_require_mfa_blocks_members_without_second_factor(actor, create_org, add_member, make_token):
    owner = actor("owner@acme.test")
    org_id = create_org(owner)
    member = actor("sales@acme.test")
    add_member(org_id, member, "sales")

    owner_mfa = _with_fva(make_token, owner, [0, 1])
    r = owner_mfa.patch(f"/api/v1/organizations/{org_id}/", {"require_mfa": True}, format="json")
    assert r.status_code == 200 and r.json()["require_mfa"] is True
    log = AuditLog.objects.filter(action="organization.updated").latest("created_at")
    assert log.metadata["changes"]["require_mfa"] == [False, True]

    blocked = member.get(f"/api/v1/organizations/{org_id}/members/")
    assert blocked.status_code == 403 and blocked.json()["error"]["code"] == "mfa_required"
    assert _with_fva(make_token, member, [0, 5]).get(f"/api/v1/organizations/{org_id}/members/").status_code == 200
    # La liste de ses organisations reste accessible : l'interface peut expliquer quoi faire.
    assert member.get("/api/v1/me/organizations/").status_code == 200


def test_enabling_require_mfa_needs_actor_mfa(actor, create_org):
    owner = actor("owner@acme.test")
    org_id = create_org(owner)
    r = owner.patch(f"/api/v1/organizations/{org_id}/", {"require_mfa": True}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "mfa_required"
    assert Organization.objects.get(id=org_id).require_mfa is False


def test_only_owner_changes_mfa_policy(actor, create_org, add_member, make_token):
    owner = actor("owner@acme.test")
    org_id = create_org(owner)
    admin = actor("admin@acme.test")
    add_member(org_id, admin, "admin")
    r = _with_fva(make_token, admin, [0, 1]).patch(f"/api/v1/organizations/{org_id}/", {"require_mfa": True},
                                                   format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "owner_only"


def test_disabling_require_mfa_needs_recent_reverification(actor, create_org, make_token):
    owner = actor("owner@acme.test")
    org_id = create_org(owner)
    Organization.objects.filter(id=org_id).update(require_mfa=True)
    stale = _with_fva(make_token, owner, [0, 120]).patch(f"/api/v1/organizations/{org_id}/",
                                                          {"require_mfa": False}, format="json")
    assert stale.status_code == 403 and stale.json()["error"]["code"] == "reverification_required"
    fresh = _with_fva(make_token, owner, [0, 2]).patch(f"/api/v1/organizations/{org_id}/",
                                                       {"require_mfa": False}, format="json")
    assert fresh.status_code == 200 and fresh.json()["require_mfa"] is False


def test_require_mfa_cannot_be_set_at_creation(actor):
    owner = actor("owner@acme.test")
    r = owner.post("/api/v1/organizations/", {"name": "Acme", "country_code": "CI", "require_mfa": True},
                   format="json")
    assert r.status_code == 201 and r.json()["require_mfa"] is False


@pytest.mark.parametrize(("fva", "expected"), [([0, -1], 403), ([0, 0], 200)])
def test_global_mfa_policy(settings, actor, create_org, make_token, fva, expected):
    owner = actor("owner@acme.test")
    org_id = create_org(owner)
    settings.MFA_REQUIRED_FOR_ALL = True
    assert _with_fva(make_token, owner, fva).get(f"/api/v1/organizations/{org_id}/").status_code == expected


def test_clerk_webhook_syncs_two_factor_flag():
    from apps.identity.models import User
    from apps.identity.services import handle_clerk_event

    handle_clerk_event("user.updated", {"id": "user_mfa1", "two_factor_enabled": True, "email_addresses": []})
    assert User.objects.get(clerk_user_id="user_mfa1").mfa_enabled is True
