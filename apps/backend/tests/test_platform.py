"""Comportements transverses : format d'erreur, en-têtes, audit immuable, outbox, validation."""

import pytest
from rest_framework.test import APIClient

from apps.audit.models import AuditLog
from apps.events.models import OutboxEvent
from apps.events.publisher import process_pending, publish, subscriber


def test_health_is_public_and_minimal():
    r = APIClient().get("/api/v1/health/")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_security_headers_present():
    r = APIClient().get("/api/v1/health/")
    assert r["Content-Security-Policy"].startswith("default-src 'none'")
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["X-Frame-Options"] == "DENY"
    assert r["Cache-Control"] == "no-store"
    assert r["X-Request-ID"]


def test_malicious_request_id_is_replaced():
    r = APIClient().get("/api/v1/health/", HTTP_X_REQUEST_ID="abc\nINJECTED log line")
    assert "\n" not in r["X-Request-ID"] and "INJECTED" not in r["X-Request-ID"]


def test_uniform_error_format(actor):
    r = actor("a@a.test").post("/api/v1/organizations/", {"name": "", "country_code": "France"}, format="json")
    body = r.json()
    assert r.status_code == 400
    assert set(body["error"]) == {"code", "message", "details", "request_id"}
    assert body["error"]["code"] == "validation_error"
    assert "name" in body["error"]["details"] and "country_code" in body["error"]["details"]


def test_cors_rejects_unknown_origin():
    r = APIClient().options("/api/v1/health/", HTTP_ORIGIN="https://evil.example.com",
                            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
    assert "Access-Control-Allow-Origin" not in r


def test_cors_allows_frontend_origin():
    r = APIClient().options("/api/v1/health/", HTTP_ORIGIN="http://localhost:5173",
                            HTTP_ACCESS_CONTROL_REQUEST_METHOD="GET")
    assert r["Access-Control-Allow-Origin"] == "http://localhost:5173"


def test_organization_validation(actor):
    client = actor("a@a.test")
    r = client.post("/api/v1/organizations/", {"name": "Acme", "country_code": "ci", "timezone": "Mars/Base",
                                               "logo_url": "http://insecure.example/logo.png"}, format="json")
    assert r.status_code == 400
    assert {"timezone", "logo_url"} <= set(r.json()["error"]["details"])


def test_audit_log_is_append_only(actor, create_org):
    create_org(actor("a@a.test"))
    entry = AuditLog.objects.first()
    entry.action = "tampered"
    with pytest.raises(PermissionError):
        entry.save()
    with pytest.raises(PermissionError):
        entry.delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()
    with pytest.raises(PermissionError):
        AuditLog.objects.update(action="x")


def test_outbox_retries_failed_handler_then_succeeds():
    calls = {"n": 0}

    @subscriber("test.flaky")
    def flaky(event):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("panne temporaire")

    event = publish("test.flaky", {"x": 1})
    process_pending()
    event.refresh_from_db()
    assert event.status == "pending" and event.attempts == 1 and "panne" in event.last_error

    OutboxEvent.objects.filter(id=event.id).update(available_at=event.created_at)
    process_pending()
    event.refresh_from_db()
    assert event.status == "done" and calls["n"] == 2


def test_organization_creation_limit(actor, create_org, settings):
    settings.MAX_ORGANIZATIONS_PER_USER = 2
    client = actor("a@a.test")
    create_org(client, "Un")
    create_org(client, "Deux")
    r = client.post("/api/v1/organizations/", {"name": "Trois", "country_code": "CI"}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "organization_limit_reached"


def test_dashboard_respects_permissions(actor, create_org, add_member):
    owner = actor("o@a.test")
    org_id = create_org(owner)
    emp = actor("e@a.test")
    add_member(org_id, emp, "employee")
    full = owner.get(f"/api/v1/organizations/{org_id}/dashboard/").json()
    limited = emp.get(f"/api/v1/organizations/{org_id}/dashboard/").json()
    assert {"members", "subscription", "recent_activity"} <= set(full)
    assert not {"members", "subscription", "recent_activity"} & set(limited)
