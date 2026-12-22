"""RelanceFX : pipeline, visibilité par rôle, intégrité multi-tenant, quotas, relances."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.events.models import OutboxEvent
from apps.subscriptions.models import PlanModule, Subscription


def url(org_id, path=""):
    return f"/api/v1/organizations/{org_id}/relancefx/{path}"


@pytest.fixture
def crm(crm_org, make_contact):
    owner, org_id = crm_org()
    contact_id = make_contact(owner, org_id)
    return owner, org_id, contact_id


def _lead(client, org_id, contact_id, **extra):
    r = client.post(url(org_id, "leads/"), {"contact_id": contact_id, "title": "Site web", "value": "500000",
                                            **extra}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_default_pipeline_is_created(crm):
    owner, org_id, _ = crm
    stages = owner.get(url(org_id, "stages/")).json()
    assert [s["name"] for s in stages][:2] == ["Nouveau", "Contacté"]
    assert {s["kind"] for s in stages} == {"open", "won", "lost"}


def test_create_lead_defaults(crm):
    owner, org_id, contact_id = crm
    lead = _lead(owner, org_id, contact_id)
    assert lead["stage"]["name"] == "Nouveau" and lead["status"] == "open"
    assert lead["currency"] == "XOF" and lead["owner"]["id"] == str(owner.user.id)
    acts = owner.get(url(org_id, f"leads/{lead['id']}/activities/")).json()
    assert acts[0]["kind"] == "created"


def test_cannot_use_contact_or_stage_of_another_org(crm, crm_org, make_contact):
    owner, org_id, contact_id = crm
    other, other_org = crm_org("x@other.test", "Autre")
    foreign_contact = make_contact(other, other_org)
    foreign_stage = other.get(url(other_org, "stages/")).json()[0]["id"]
    r = owner.post(url(org_id, "leads/"), {"contact_id": foreign_contact, "title": "Vol"}, format="json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "contact_not_found"
    r = owner.post(url(org_id, "leads/"), {"contact_id": contact_id, "title": "Vol", "stage_id": foreign_stage},
                   format="json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "stage_not_found"
    lead = _lead(owner, org_id, contact_id)
    r = owner.post(url(org_id, f"leads/{lead['id']}/move/"), {"stage_id": foreign_stage}, format="json")
    assert r.status_code == 404


def test_sales_only_see_their_own_leads(crm, actor, add_member):
    owner, org_id, contact_id = crm
    s1, s2, manager = actor("s1@crm.test"), actor("s2@crm.test"), actor("m@crm.test")
    add_member(org_id, s1, "sales")
    add_member(org_id, s2, "sales")
    add_member(org_id, manager, "manager")
    lead = _lead(s1, org_id, contact_id)

    assert s2.get(url(org_id, "leads/")).json()["count"] == 0
    assert s2.get(url(org_id, f"leads/{lead['id']}/")).status_code == 404
    assert s2.patch(url(org_id, f"leads/{lead['id']}/"), {"title": "Pirate"}, format="json").status_code == 404
    assert s2.post(url(org_id, f"leads/{lead['id']}/activities/"), {"body": "x"}, format="json").status_code == 404
    assert manager.get(url(org_id, "leads/")).json()["count"] == 1
    assert s1.get(url(org_id, "pipeline/")).json()["leads"][0]["id"] == lead["id"]
    assert s2.get(url(org_id, "pipeline/")).json()["leads"] == []


def test_assignment_rules(crm, actor, add_member):
    owner, org_id, contact_id = crm
    sales, manager, accountant = actor("s@crm.test"), actor("m@crm.test"), actor("a@crm.test")
    add_member(org_id, sales, "sales")
    add_member(org_id, manager, "manager")
    add_member(org_id, accountant, "accountant")

    r = sales.post(url(org_id, "leads/"),
                   {"contact_id": contact_id, "title": "Deal X", "owner_id": str(manager.user.id)},
                   format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "assign_forbidden", r.json()

    lead = _lead(manager, org_id, contact_id, owner_id=str(sales.user.id))
    assert lead["owner"]["id"] == str(sales.user.id)
    assert sales.get("/api/v1/notifications/").json()["unread_count"] == 1
    # Un comptable n'a pas accès à RelanceFX : il ne peut pas recevoir d'opportunité.
    r = manager.patch(url(org_id, f"leads/{lead['id']}/"), {"owner_id": str(accountant.user.id)}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "assignee_no_access"
    # Un commercial ne peut pas supprimer.
    assert sales.delete(url(org_id, f"leads/{lead['id']}/")).status_code == 403
    assert manager.delete(url(org_id, f"leads/{lead['id']}/")).status_code == 204


def test_winning_a_lead_publishes_conversion(crm):
    owner, org_id, contact_id = crm
    lead = _lead(owner, org_id, contact_id)
    stages = {s["kind"]: s for s in owner.get(url(org_id, "stages/")).json()}
    r = owner.post(url(org_id, f"leads/{lead['id']}/move/"), {"stage_id": stages["won"]["id"]}, format="json")
    assert r.status_code == 200 and r.json()["status"] == "won" and r.json()["won_at"]
    assert OutboxEvent.objects.filter(event_type="lead.converted", payload__lead_id=lead["id"]).exists()

    r = owner.post(url(org_id, f"leads/{lead['id']}/move/"),
                   {"stage_id": stages["lost"]["id"], "lost_reason": "Budget"}, format="json")
    assert r.json()["status"] == "lost" and r.json()["won_at"] is None and r.json()["lost_reason"] == "Budget"
    kinds = [a["kind"] for a in owner.get(url(org_id, f"leads/{lead['id']}/activities/")).json()]
    assert kinds[:2] == ["lost", "won"]
    stats = owner.get(url(org_id, "stats/")).json()
    assert stats["conversion_rate_90d"] == 0 and stats["open"]["count"] == 0


def test_lead_quota_of_plan(crm):
    owner, org_id, contact_id = crm
    sub = Subscription.objects.get(organization_id=org_id, status="trialing")
    PlanModule.objects.filter(plan=sub.plan, module__code="relancefx").update(limits={"max_leads": 2})
    _lead(owner, org_id, contact_id)
    _lead(owner, org_id, contact_id)
    r = owner.post(url(org_id, "leads/"), {"contact_id": contact_id, "title": "3e"}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "quota_reached"


def test_followups_lifecycle(crm, actor, add_member):
    owner, org_id, contact_id = crm
    lead = _lead(owner, org_id, contact_id)
    past = (timezone.now() - timedelta(hours=2)).isoformat()
    r = owner.post(url(org_id, f"leads/{lead['id']}/followups/"),
                   {"kind": "call", "title": "Rappeler Awa", "due_at": past}, format="json")
    assert r.status_code == 201
    fu = r.json()
    assert owner.get(url(org_id, "followups/"), {"scope": "overdue"}).json()["count"] == 1
    assert owner.get(url(org_id, "stats/")).json()["followups"]["overdue"] == 1

    outsider_sales = actor("s@crm.test")
    add_member(org_id, outsider_sales, "sales")
    assert outsider_sales.post(url(org_id, f"followups/{fu['id']}/complete/"), {}, format="json").status_code == 404

    r = owner.post(url(org_id, f"followups/{fu['id']}/complete/"), {"notes": "Intéressée"}, format="json")
    assert r.status_code == 200 and r.json()["done_at"]
    assert owner.post(url(org_id, f"followups/{fu['id']}/complete/"), {}, format="json").status_code == 409
    assert owner.get(url(org_id, "followups/"), {"scope": "done"}).json()["count"] == 1


def test_pipeline_configuration_rules(crm, actor, add_member):
    owner, org_id, contact_id = crm
    stages = owner.get(url(org_id, "stages/")).json()
    lead = _lead(owner, org_id, contact_id)
    r = owner.delete(url(org_id, f"stages/{lead['stage']['id']}/"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "stage_in_use"
    won = next(s for s in stages if s["kind"] == "won")
    r = owner.delete(url(org_id, f"stages/{won['id']}/"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "stage_kind_required"
    r = owner.post(url(org_id, "stages/"), {"name": "Démo", "probability": 50}, format="json")
    assert r.status_code == 201
    ids = [s["id"] for s in owner.get(url(org_id, "stages/")).json()]
    assert owner.post(url(org_id, "stages/reorder/"), {"stage_ids": ids[:-1]}, format="json").status_code == 400
    r = owner.post(url(org_id, "stages/reorder/"), {"stage_ids": list(reversed(ids))}, format="json")
    assert [s["id"] for s in r.json()] == list(reversed(ids))

    sales = actor("s@crm.test")
    add_member(org_id, sales, "sales")
    assert sales.post(url(org_id, "stages/"), {"name": "Hack"}, format="json").status_code == 403


def test_expired_subscription_blocks_module(crm):
    owner, org_id, _ = crm
    Subscription.objects.filter(organization_id=org_id, status="trialing").update(
        trial_ends_at=timezone.now() - timedelta(seconds=1), current_period_end=timezone.now() - timedelta(seconds=1))
    r = owner.get(url(org_id, "leads/"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "module_inactive"
