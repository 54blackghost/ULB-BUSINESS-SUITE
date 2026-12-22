"""
Isolation multi-tenant : l'entreprise A ne doit JAMAIS voir ni modifier les données de B.

Chaque route scoped par organisation est attaquée par un utilisateur extérieur.
Toute nouvelle route /organizations/{id}/... doit être ajoutée à ORG_ROUTES.
"""

import uuid

import pytest

from apps.organizations.models import Membership, Organization

ORG_ROUTES = [
    ("get", "{org}/"),
    ("patch", "{org}/"),
    ("delete", "{org}/"),
    ("get", "{org}/dashboard/"),
    ("get", "{org}/members/"),
    ("post", "{org}/members/invite/"),
    ("get", "{org}/invitations/"),
    ("get", "{org}/roles/"),
    ("post", "{org}/roles/"),
    ("get", "{org}/modules/"),
    ("post", "{org}/modules/billfx/activate/"),
    ("post", "{org}/modules/billfx/deactivate/"),
    ("get", "{org}/subscription/"),
    ("post", "{org}/subscription/checkout/"),
    ("post", "{org}/subscription/cancel/"),
    ("get", "{org}/subscription/invoices/"),
    ("get", "{org}/audit-logs/"),
    # Répertoire de contacts et logiciels FX
    ("get", "{org}/contacts/"),
    ("post", "{org}/contacts/"),
    ("get", "{org}/relancefx/leads/"),
    ("post", "{org}/relancefx/leads/"),
    ("get", "{org}/relancefx/pipeline/"),
    ("get", "{org}/relancefx/stats/"),
    ("get", "{org}/relancefx/members/"),
    ("get", "{org}/relancefx/stages/"),
    ("post", "{org}/relancefx/stages/"),
    ("get", "{org}/relancefx/followups/"),
    ("get", "{org}/teambox/conversations/"),
    ("post", "{org}/teambox/conversations/"),
    ("get", "{org}/teambox/stats/"),
    ("get", "{org}/teambox/agents/"),
]


@pytest.fixture
def two_tenants(actor, create_org):
    alice, bob = actor("alice@a.test"), actor("bob@b.test")
    return alice, create_org(alice, "Entreprise A"), bob, create_org(bob, "Entreprise B")


@pytest.mark.parametrize(("method", "route"), ORG_ROUTES)
def test_outsider_gets_404_on_every_org_route(two_tenants, method, route):
    alice, org_a, bob, _ = two_tenants
    url = "/api/v1/organizations/" + route.format(org=org_a)
    response = getattr(bob, method)(url, {}, format="json")
    # 404 et non 403 : on ne confirme même pas l'existence de l'organisation.
    assert response.status_code == 404, (method, url, response.content)


def test_random_org_id_gives_404(actor):
    assert actor("x@x.test").get(f"/api/v1/organizations/{uuid.uuid4()}/").status_code == 404


def test_org_list_only_contains_own_orgs(two_tenants):
    alice, org_a, bob, org_b = two_tenants
    ids = {o["id"] for o in bob.get("/api/v1/organizations/").json()}
    assert ids == {org_b}
    mine = bob.get("/api/v1/me/organizations/").json()
    assert [m["organization"]["id"] for m in mine] == [org_b]


def test_cannot_act_on_member_of_other_org_via_own_org(two_tenants):
    """Bob utilise SA propre organisation dans l'URL avec l'id d'un membre de A."""
    alice, org_a, bob, org_b = two_tenants
    alice_membership = Membership.objects.get(organization_id=org_a, user=alice.user)
    r = bob.delete(f"/api/v1/organizations/{org_b}/members/{alice_membership.id}/")
    assert r.status_code == 404
    assert Membership.objects.get(id=alice_membership.id).status == "active"


def test_cannot_move_data_with_organization_field_in_body(two_tenants):
    alice, org_a, bob, org_b = two_tenants
    r = bob.patch(f"/api/v1/organizations/{org_b}/", {"organization": org_a, "status": "suspended"}, format="json")
    assert r.status_code == 400  # champs inconnus / en lecture seule rejetés explicitement
    assert Organization.objects.get(id=org_b).status == "active"


def test_removed_member_loses_access(two_tenants, actor, add_member):
    alice, org_a, *_ = two_tenants
    carol = actor("carol@a.test")
    m = add_member(org_a, carol, "admin")
    assert carol.get(f"/api/v1/organizations/{org_a}/").status_code == 200
    m.status = Membership.Status.REMOVED
    m.save()
    assert carol.get(f"/api/v1/organizations/{org_a}/").status_code == 404


def test_deactivated_org_is_unreachable(two_tenants):
    alice, org_a, *_ = two_tenants
    slug = Organization.objects.get(id=org_a).slug
    r = alice.delete(f"/api/v1/organizations/{org_a}/", {"confirm_slug": slug}, format="json")
    assert r.status_code == 204
    assert alice.get(f"/api/v1/organizations/{org_a}/").status_code == 404


def test_notifications_are_private(two_tenants):
    from apps.notifications.services import notify

    alice, _, bob, _ = two_tenants
    n = notify(alice.user, "Secret", "Pour Alice uniquement")
    assert bob.get("/api/v1/notifications/").json()["count"] == 0
    assert bob.patch(f"/api/v1/notifications/{n.id}/read/").status_code == 404
