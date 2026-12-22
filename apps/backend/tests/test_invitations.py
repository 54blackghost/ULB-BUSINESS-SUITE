"""Invitations : cycle complet et protections (hachage, expiration, liaison à l'email)."""

import hashlib
import re
from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.access.services import get_system_role
from apps.organizations.models import Invitation, Membership


@pytest.fixture
def org(actor, create_org):
    owner = actor("owner@acme.test")
    return owner, create_org(owner)


def _invite(owner, org_id, email, role="employee", capture=None):
    with capture(execute=True):
        r = owner.post(f"/api/v1/organizations/{org_id}/members/invite/",
                       {"email": email, "role_id": str(get_system_role(role).id)}, format="json")
    assert r.status_code == 201, r.content
    token = re.search(r"#token=([\w\-]+)", mail.outbox[-1].body).group(1)
    return r.json()["id"], token


def test_full_invitation_flow(org, actor, django_capture_on_commit_callbacks):
    owner, org_id = org
    _, token = _invite(owner, org_id, "Bob@Acme.test", capture=django_capture_on_commit_callbacks)
    bob = actor("bob@acme.test")

    preview = bob.post("/api/v1/invitations/preview/", {"token": token}, format="json")
    assert preview.status_code == 200 and preview.json()["organization_name"] == "Acme SARL"

    r = bob.post("/api/v1/invitations/accept/", {"token": token}, format="json")
    assert r.status_code == 201 and r.json()["role"]["slug"] == "employee"
    assert bob.get(f"/api/v1/organizations/{org_id}/").status_code == 200
    # Token à usage unique.
    assert bob.post("/api/v1/invitations/accept/", {"token": token}, format="json").status_code == 404


def test_raw_token_is_never_stored(org, django_capture_on_commit_callbacks):
    owner, org_id = org
    inv_id, token = _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    inv = Invitation.objects.get(id=inv_id)
    assert inv.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str(Invitation.objects.filter(id=inv_id).values().first())


def test_invitation_requires_matching_verified_email(org, actor, django_capture_on_commit_callbacks):
    owner, org_id = org
    _, token = _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    mallory = actor("mallory@evil.test")
    r = mallory.post("/api/v1/invitations/accept/", {"token": token}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "invitation_email_mismatch"
    unverified = actor("bob@acme.test", verified=False)
    r = unverified.post("/api/v1/invitations/accept/", {"token": token}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "email_not_verified"


def test_expired_and_revoked_invitations_are_invalid(org, actor, django_capture_on_commit_callbacks):
    owner, org_id = org
    inv_id, token = _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    Invitation.objects.filter(id=inv_id).update(expires_at=timezone.now() - timedelta(minutes=1))
    bob = actor("bob@acme.test")
    assert bob.post("/api/v1/invitations/accept/", {"token": token}, format="json").status_code == 404

    inv2, token2 = _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    assert owner.post(f"/api/v1/organizations/{org_id}/invitations/{inv2}/revoke/").status_code == 200
    assert bob.post("/api/v1/invitations/accept/", {"token": token2}, format="json").status_code == 404


def test_resend_invalidates_previous_link(org, actor, django_capture_on_commit_callbacks):
    owner, org_id = org
    inv_id, old_token = _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    with django_capture_on_commit_callbacks(execute=True):
        assert owner.post(f"/api/v1/organizations/{org_id}/invitations/{inv_id}/resend/").status_code == 200
    new_token = re.search(r"#token=([\w\-]+)", mail.outbox[-1].body).group(1)
    bob = actor("bob@acme.test")
    assert bob.post("/api/v1/invitations/accept/", {"token": old_token}, format="json").status_code == 404
    assert bob.post("/api/v1/invitations/accept/", {"token": new_token}, format="json").status_code == 201


def test_duplicate_and_existing_member_invites_are_rejected(org, django_capture_on_commit_callbacks):
    owner, org_id = org
    _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    role = str(get_system_role("employee").id)
    r = owner.post(f"/api/v1/organizations/{org_id}/members/invite/", {"email": "bob@acme.test", "role_id": role},
                   format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "invitation_pending"
    r = owner.post(f"/api/v1/organizations/{org_id}/members/invite/",
                   {"email": "owner@acme.test", "role_id": role}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_member"


def test_seat_limit_of_plan_is_enforced(org, django_capture_on_commit_callbacks):
    """Offre Starter = 3 utilisateurs : owner + 2 invitations, la 3e est refusée."""
    owner, org_id = org
    _invite(owner, org_id, "u1@acme.test", capture=django_capture_on_commit_callbacks)
    _invite(owner, org_id, "u2@acme.test", capture=django_capture_on_commit_callbacks)
    r = owner.post(f"/api/v1/organizations/{org_id}/members/invite/",
                   {"email": "u3@acme.test", "role_id": str(get_system_role("employee").id)}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "seat_limit_reached"


def test_invitation_is_audited(org, django_capture_on_commit_callbacks):
    owner, org_id = org
    _invite(owner, org_id, "bob@acme.test", capture=django_capture_on_commit_callbacks)
    actions = [a["action"] for a in owner.get(f"/api/v1/organizations/{org_id}/audit-logs/").json()["results"]]
    assert "member.invited" in actions and "organization.created" in actions
    assert Membership.objects.filter(organization_id=org_id).count() == 1
