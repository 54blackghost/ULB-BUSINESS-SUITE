"""Répertoire de contacts partagé."""


def test_contacts_require_an_active_crm_module(actor, create_org):
    owner = actor("o@a.test")
    org_id = create_org(owner)  # Starter : RelanceFX inclus mais pas activé
    r = owner.get(f"/api/v1/organizations/{org_id}/contacts/")
    assert r.status_code == 403 and r.json()["error"]["code"] == "module_inactive"
    owner.post(f"/api/v1/organizations/{org_id}/modules/relancefx/activate/")
    assert owner.get(f"/api/v1/organizations/{org_id}/contacts/").status_code == 200


def test_contact_crud_search_and_archive(crm_org):
    owner, org_id = crm_org()
    base = f"/api/v1/organizations/{org_id}/contacts/"
    r = owner.post(base, {"kind": "company", "company_name": "Sotra", "email": "Contact@Sotra.ci",
                          "tags": ["vip", "transport"], "marketing_consent": True}, format="json")
    assert r.status_code == 201
    body = r.json()
    assert body["email"] == "contact@sotra.ci" and body["display_name"] == "Sotra"
    assert body["marketing_consent_at"] is not None and body["owner"]["id"] == str(owner.user.id)

    assert owner.get(base, {"q": "sotra"}).json()["count"] == 1
    assert owner.patch(f"{base}{body['id']}/", {"city": "Abidjan"}, format="json").json()["city"] == "Abidjan"
    assert owner.delete(f"{base}{body['id']}/").status_code == 204
    assert owner.get(base).json()["count"] == 0
    assert owner.get(base, {"archived": "true"}).json()["count"] == 1


def test_duplicate_detection(crm_org):
    owner, org_id = crm_org()
    base = f"/api/v1/organizations/{org_id}/contacts/"
    first = owner.post(base, {"first_name": "Awa", "phone": "+225 0101"}, format="json").json()
    r = owner.post(base, {"first_name": "Awa K.", "whatsapp": "+225 0101"}, format="json")
    assert r.status_code == 409 and r.json()["error"]["details"]["existing_id"] == first["id"]
    assert owner.post(f"{base}?allow_duplicate=true", {"first_name": "Awa K.", "whatsapp": "+225 0101"},
                      format="json").status_code == 201


def test_contact_validation(crm_org):
    owner, org_id = crm_org()
    base = f"/api/v1/organizations/{org_id}/contacts/"
    assert owner.post(base, {}, format="json").json()["error"]["code"] == "contact_empty"
    r = owner.post(base, {"first_name": "X", "phone": "abc<script>", "tags": ["<b>"]}, format="json")
    assert r.status_code == 400 and {"phone", "tags"} <= set(r.json()["error"]["details"])
    assert owner.post(base, {"first_name": "X", "organization": "x"}, format="json").status_code == 400


def test_owner_must_be_member(crm_org, actor):
    owner, org_id = crm_org()
    outsider = actor("out@else.test")
    r = owner.post(f"/api/v1/organizations/{org_id}/contacts/", {"first_name": "A", "owner_id": str(outsider.user.id)},
                   format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "assignee_invalid"


def test_employee_cannot_read_contacts(crm_org, actor, add_member):
    owner, org_id = crm_org()
    emp = actor("emp@crm.test")
    add_member(org_id, emp, "employee")
    assert emp.get(f"/api/v1/organizations/{org_id}/contacts/").status_code == 403
