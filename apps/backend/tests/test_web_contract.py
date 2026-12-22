"""Contrat front/back : les charges utiles exactement telles que l'application web les envoie.

Si un formulaire React évolue, ces tests garantissent que l'API l'accepte toujours
(et inversement qu'un durcissement backend ne casse pas silencieusement l'interface).
"""

FULL_CONTACT_FORM = {
    "kind": "person", "first_name": "Awa", "last_name": "Koné", "company_name": "", "job_title": "",
    "email": "", "phone": "+225 07 00 00 00", "whatsapp": "", "city": "", "country_code": "", "source": "manual",
    "notes": "", "marketing_consent": False, "tags": [],
}


def test_contact_edit_form_sends_every_field(crm_org, make_contact):
    owner, org_id = crm_org()
    contact_id = make_contact(owner, org_id, first_name="Awa", phone="+225 07 00 00 00")
    r = owner.patch(f"/api/v1/organizations/{org_id}/contacts/{contact_id}/",
                    {**FULL_CONTACT_FORM, "city": "Bouaké", "tags": ["vip"], "marketing_consent": True}, format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["city"] == "Bouaké" and r.json()["marketing_consent_at"] is not None


def test_contact_create_form_without_empty_fields(crm_org):
    owner, org_id = crm_org()
    payload = {k: v for k, v in FULL_CONTACT_FORM.items() if v not in ("", None)}  # compact() côté web
    r = owner.post(f"/api/v1/organizations/{org_id}/contacts/", payload, format="json")
    assert r.status_code == 201, r.json()


def test_lead_followup_and_conversation_forms(crm_org, make_contact):
    owner, org_id = crm_org()
    base = f"/api/v1/organizations/{org_id}"
    contact_id = make_contact(owner, org_id, first_name="Moussa")

    conv = owner.post(f"{base}/teambox/conversations/", {
        "contact_id": contact_id, "channel": "whatsapp", "subject": "", "body": "Bonjour",
        "direction": "inbound", "assign_to_me": True}, format="json")
    assert conv.status_code == 201, conv.json()

    # Création d'opportunité depuis TeamBox (montant saisi comme texte, étape/responsable omis)
    lead = owner.post(f"{base}/relancefx/leads/", {
        "title": "Commande", "value": "150000", "currency": "XOF", "source": "teambox",
        "contact_id": contact_id, "source_reference": conv.json()["id"]}, format="json")
    assert lead.status_code == 201, lead.json()
    lead_id = lead.json()["id"]

    edit = owner.patch(f"{base}/relancefx/leads/{lead_id}/", {
        "title": "Commande 2", "currency": "XOF", "expected_close_date": None, "value": "200000",
        "owner_id": str(owner.user.id)}, format="json")
    assert edit.status_code == 200, edit.json()

    fu = owner.post(f"{base}/relancefx/leads/{lead_id}/followups/", {
        "kind": "call", "title": "Rappeler", "due_at": "2030-01-01T09:00:00.000Z", "notes": ""}, format="json")
    assert fu.status_code == 201, fu.json()

    for direction in ("outbound", "note", "inbound"):
        m = owner.post(f"{base}/teambox/conversations/{conv.json()['id']}/messages/",
                       {"direction": direction, "body": "ok"}, format="json")
        assert m.status_code == 201, m.json()

    assert owner.get(f"{base}/relancefx/leads/", {"contact": contact_id, "page_size": 10}).json()["count"] == 1
    assert owner.get(f"{base}/teambox/conversations/", {"contact": contact_id, "status": "all",
                                                        "page_size": 20}).json()["count"] == 1
