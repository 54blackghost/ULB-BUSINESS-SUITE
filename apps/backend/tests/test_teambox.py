"""TeamBox : boîte partagée, visibilité, assignation et interconnexion avec RelanceFX."""

import pytest

from apps.events.publisher import process_pending
from apps.teambox.models import Conversation


def url(org_id, path=""):
    return f"/api/v1/organizations/{org_id}/teambox/{path}"


@pytest.fixture
def inbox(crm_org, make_contact):
    owner, org_id = crm_org()
    return owner, org_id, make_contact(owner, org_id)


def _conversation(client, org_id, contact_id, **extra):
    r = client.post(url(org_id, "conversations/"), {"contact_id": contact_id, "channel": "whatsapp",
                                                    "body": "Bonjour, je voudrais un devis.", **extra}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def test_teambox_needs_its_module(actor, create_org):
    owner = actor("o@a.test")
    org_id = create_org(owner)  # Starter : TeamBox non inclus
    r = owner.get(url(org_id, "conversations/"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "module_inactive"


def test_conversation_flow(inbox):
    owner, org_id, contact_id = inbox
    conv = _conversation(owner, org_id, contact_id)
    assert conv["status"] == "open" and conv["assigned_to"]["id"] == str(owner.user.id)
    assert conv["last_message_preview"].startswith("Bonjour")

    msgs = url(org_id, f"conversations/{conv['id']}/messages/")
    owner.post(msgs, {"direction": "outbound", "body": "Avec plaisir !"}, format="json")
    owner.post(msgs, {"direction": "note", "body": "Client important"}, format="json")
    data = owner.get(msgs).json()
    assert [m["direction"] for m in data] == ["inbound", "outbound", "note"]
    detail = owner.get(url(org_id, f"conversations/{conv['id']}/")).json()
    assert detail["last_message_preview"] == "Avec plaisir !"  # une note interne ne change pas l'aperçu

    owner.patch(url(org_id, f"conversations/{conv['id']}/"), {"status": "closed"}, format="json")
    assert owner.get(url(org_id, "conversations/")).json()["count"] == 0
    owner.post(msgs, {"direction": "inbound", "body": "Encore moi"}, format="json")
    assert owner.get(url(org_id, f"conversations/{conv['id']}/")).json()["status"] == "open"


def test_agents_see_only_their_and_unassigned_conversations(inbox, actor, add_member):
    owner, org_id, contact_id = inbox
    e1, e2 = actor("e1@crm.test"), actor("e2@crm.test")
    add_member(org_id, e1, "employee")
    add_member(org_id, e2, "employee")
    mine = _conversation(e1, org_id, contact_id)
    free = _conversation(owner, org_id, contact_id, assign_to_me=False)

    visible = {c["id"] for c in e2.get(url(org_id, "conversations/")).json()["results"]}
    assert visible == {free["id"]}
    assert e2.get(url(org_id, f"conversations/{mine['id']}/messages/")).status_code == 404
    # Répondre à une conversation libre la prend en charge.
    e2.post(url(org_id, f"conversations/{free['id']}/messages/"), {"body": "Je m'en occupe"}, format="json")
    assert e2.get(url(org_id, f"conversations/{free['id']}/")).json()["assigned_to"]["id"] == str(e2.user.id)
    assert e1.get(url(org_id, f"conversations/{free['id']}/")).status_code == 404


def test_assignment_permissions(inbox, actor, add_member):
    owner, org_id, contact_id = inbox
    sales, manager, accountant = actor("s@crm.test"), actor("m@crm.test"), actor("a@crm.test")
    add_member(org_id, sales, "sales")
    add_member(org_id, manager, "manager")
    add_member(org_id, accountant, "accountant")
    conv = _conversation(sales, org_id, contact_id)
    assign = url(org_id, f"conversations/{conv['id']}/assign/")

    r = sales.post(assign, {"user_id": str(manager.user.id)}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "assign_forbidden"
    r = manager.post(assign, {"user_id": str(accountant.user.id)}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "assignee_no_access"
    r = manager.post(assign, {"user_id": str(owner.user.id)}, format="json")
    assert r.status_code == 200 and r.json()["assigned_to"]["id"] == str(owner.user.id)
    assert {u["email"] for u in manager.get(url(org_id, "agents/")).json()} >= {"s@crm.test", "m@crm.test"}
    assert "a@crm.test" not in {u["email"] for u in manager.get(url(org_id, "agents/")).json()}


def test_conversation_becomes_lead_in_relancefx(inbox):
    """Le parcours de la spécification : TeamBox reçoit, le commercial crée l'opportunité, RelanceFX suit."""
    owner, org_id, contact_id = inbox
    conv = _conversation(owner, org_id, contact_id)
    r = owner.post(f"/api/v1/organizations/{org_id}/relancefx/leads/",
                   {"contact_id": contact_id, "title": "Devis WhatsApp", "source": "teambox",
                    "source_reference": conv["id"]}, format="json")
    lead = r.json()
    process_pending()

    detail = owner.get(url(org_id, f"conversations/{conv['id']}/")).json()
    assert detail["lead_reference"] == lead["id"]
    notes = [m["body"] for m in owner.get(url(org_id, f"conversations/{conv['id']}/messages/")).json()
             if m["is_system"]]
    assert any("Devis WhatsApp" in n for n in notes)

    won = next(s for s in owner.get(f"/api/v1/organizations/{org_id}/relancefx/stages/").json() if s["kind"] == "won")
    owner.post(f"/api/v1/organizations/{org_id}/relancefx/leads/{lead['id']}/move/", {"stage_id": won["id"]},
               format="json")
    process_pending()
    notes = [m["body"] for m in owner.get(url(org_id, f"conversations/{conv['id']}/messages/")).json()]
    assert any("gagnée" in n for n in notes)
    # Côté RelanceFX, on retrouve l'opportunité depuis la conversation.
    found = owner.get(f"/api/v1/organizations/{org_id}/relancefx/leads/", {"source_reference": conv["id"]}).json()
    assert found["count"] == 1


def test_lead_cannot_hijack_conversation_of_another_org(inbox, crm_org, make_contact):
    owner, org_id, contact_id = inbox
    victim_conv = _conversation(owner, org_id, contact_id)
    attacker, attacker_org = crm_org("evil@else.test", "Evil")
    attacker_contact = make_contact(attacker, attacker_org)
    attacker.post(f"/api/v1/organizations/{attacker_org}/relancefx/leads/",
                  {"contact_id": attacker_contact, "title": "Hijack", "source": "teambox",
                   "source_reference": victim_conv["id"]}, format="json")
    process_pending()
    assert Conversation.objects.get(id=victim_conv["id"]).lead_reference is None
    assert not [m for m in owner.get(url(org_id, f"conversations/{victim_conv['id']}/messages/")).json()
                if m["is_system"]]


def test_stats(inbox):
    owner, org_id, contact_id = inbox
    _conversation(owner, org_id, contact_id)
    _conversation(owner, org_id, contact_id, assign_to_me=False)
    assert owner.get(url(org_id, "stats/")).json() == {"open": 2, "pending": 0, "unassigned": 1, "mine": 1}
