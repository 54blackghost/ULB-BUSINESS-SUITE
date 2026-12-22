"""Webhooks Clerk : signature, anti-rejeu, idempotence, données obsolètes."""

import json
import time

from django.conf import settings
from rest_framework.test import APIClient

from apps.events.publisher import process_pending
from apps.identity.models import User
from apps.identity.webhooks import sign
from apps.organizations.models import Membership

URL = "/api/v1/webhooks/clerk/"


def _payload(event_type="user.created", user_id="user_hook1", email="hook@ulb.test", updated_at=1000):
    return {"type": event_type, "data": {
        "id": user_id, "first_name": "Hook", "last_name": "User", "image_url": "https://img.clerk.com/a.png",
        "primary_email_address_id": "idn_1", "updated_at": updated_at,
        "email_addresses": [{"id": "idn_1", "email_address": email, "verification": {"status": "verified"}}],
    }}


def _post(payload, *, msg_id="msg_1", timestamp=None, signature=None):
    body = json.dumps(payload).encode()
    ts = str(timestamp if timestamp is not None else int(time.time()))
    sig = signature or sign(settings.CLERK_WEBHOOK_SECRET, msg_id, ts, body)
    return APIClient().generic("POST", URL, body, content_type="application/json",
                               HTTP_SVIX_ID=msg_id, HTTP_SVIX_TIMESTAMP=ts, HTTP_SVIX_SIGNATURE=f"v1,{sig}")


def test_valid_webhook_creates_user():
    assert _post(_payload()).status_code == 200
    user = User.objects.get(clerk_user_id="user_hook1")
    assert user.email == "hook@ulb.test" and user.email_verified and user.first_name == "Hook"


def test_invalid_signature_is_rejected():
    response = _post(_payload(), signature="Zm9yZ2Vk")
    assert response.status_code == 400
    assert not User.objects.filter(clerk_user_id="user_hook1").exists()


def test_replayed_old_webhook_is_rejected():
    assert _post(_payload(), timestamp=int(time.time()) - 3600).status_code == 400


def test_missing_headers_are_rejected():
    assert APIClient().post(URL, _payload(), format="json").status_code == 400


def test_duplicate_delivery_is_idempotent():
    _post(_payload(), msg_id="msg_dup")
    response = _post(_payload(email="changed@ulb.test", updated_at=2000), msg_id="msg_dup")
    assert response.json()["status"] == "duplicate"
    assert User.objects.get(clerk_user_id="user_hook1").email == "hook@ulb.test"


def test_out_of_order_stale_update_is_ignored():
    _post(_payload(event_type="user.updated", email="new@ulb.test", updated_at=5000), msg_id="m1")
    _post(_payload(event_type="user.updated", email="old@ulb.test", updated_at=4000), msg_id="m2")
    assert User.objects.get(clerk_user_id="user_hook1").email == "new@ulb.test"


def test_user_deleted_deactivates_and_revokes_access(actor, create_org):
    owner = actor("owner@ulb.test")
    org_id = create_org(owner)
    _post({"type": "user.deleted", "data": {"id": owner.user.clerk_user_id, "deleted": True}}, msg_id="del")
    process_pending()
    owner.user.refresh_from_db()
    assert not owner.user.is_active and owner.user.email is None
    assert Membership.objects.get(organization_id=org_id, user=owner.user).status == "suspended"
    assert owner.get("/api/v1/me/").status_code == 401
