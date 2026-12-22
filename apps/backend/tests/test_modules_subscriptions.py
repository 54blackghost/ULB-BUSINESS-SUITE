"""Module Registry et abonnements : droits d'accès dérivés de l'offre."""

import pytest

from apps.subscriptions.models import Subscription


@pytest.fixture
def org(actor, create_org):
    owner = actor("owner@acme.test")
    return owner, create_org(owner)


def _modules(client, org_id):
    return {m["code"]: m for m in client.get(f"/api/v1/organizations/{org_id}/modules/").json()}


def test_new_org_gets_default_starter_plan(org):
    owner, org_id = org
    sub = owner.get(f"/api/v1/organizations/{org_id}/subscription/").json()
    assert sub["plan"]["code"] == "starter" and sub["status"] == "active"
    mods = _modules(owner, org_id)
    assert mods["billfx"]["is_entitled"] and not mods["teambox"]["is_entitled"]


def test_activate_entitled_module(org):
    owner, org_id = org
    r = owner.post(f"/api/v1/organizations/{org_id}/modules/billfx/activate/")
    assert r.status_code == 200 and r.json()["is_active"]
    r = owner.post(f"/api/v1/organizations/{org_id}/modules/billfx/activate/")
    assert r.status_code == 409


def test_cannot_activate_module_outside_plan(org):
    owner, org_id = org
    r = owner.post(f"/api/v1/organizations/{org_id}/modules/teambox/activate/")
    assert r.status_code == 403 and r.json()["error"]["code"] == "module_not_in_plan"


def test_unknown_module_is_404(org):
    owner, org_id = org
    assert owner.post(f"/api/v1/organizations/{org_id}/modules/nope/activate/").status_code == 404


def test_upgrade_starts_trial_once(org):
    owner, org_id = org
    r = owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "business"},
                   format="json")
    assert r.status_code == 200 and r.json()["status"] == "trialing"
    assert owner.post(f"/api/v1/organizations/{org_id}/modules/teambox/activate/").status_code == 200

    # Retour au gratuit : les modules non couverts sont désactivés automatiquement.
    r = owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "starter"}, format="json")
    assert r.status_code == 200
    assert not _modules(owner, org_id)["teambox"]["is_active"]

    # Un second essai gratuit n'est pas possible : paiement requis.
    r = owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "suite"}, format="json")
    assert r.status_code == 402 and r.json()["error"]["code"] == "payment_provider_not_configured"
    assert Subscription.objects.filter(organization_id=org_id, status__in=["active", "trialing"]).count() == 1


def test_free_plan_cannot_be_cancelled(org):
    owner, org_id = org
    r = owner.post(f"/api/v1/organizations/{org_id}/subscription/cancel/")
    assert r.status_code == 400 and r.json()["error"]["code"] == "free_plan_not_cancellable"


def test_expired_subscription_grants_nothing(org):
    from datetime import timedelta

    from django.utils import timezone

    owner, org_id = org
    owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "business"}, format="json")
    Subscription.objects.filter(organization_id=org_id, status="trialing").update(
        trial_ends_at=timezone.now() - timedelta(seconds=1), current_period_end=timezone.now() - timedelta(seconds=1))
    r = owner.post(f"/api/v1/organizations/{org_id}/modules/teambox/activate/")
    assert r.status_code == 403


def test_public_catalogs(org):
    owner, _ = org
    assert len(owner.get("/api/v1/modules/").json()) == 7
    assert [p["code"] for p in owner.get("/api/v1/plans/").json()] == ["starter", "business", "suite"]
