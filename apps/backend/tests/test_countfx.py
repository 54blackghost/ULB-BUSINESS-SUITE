"""CountFX : partie double, immuabilité, numérotation, clôture, extournes, dépenses, écritures
automatiques BillFX (idempotence, devise, rattrapage), états, export CSV, droits et isolation."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.countfx.models import Entry, UnpostedEvent
from apps.events.models import OutboxEvent
from apps.events.publisher import process_event_id, process_pending

TODAY = timezone.localdate()
YEAR = TODAY.year


def url(org_id, path=""):
    return f"/api/v1/organizations/{org_id}/countfx/{path}"


def bfx(org_id, path=""):
    return f"/api/v1/organizations/{org_id}/billfx/{path}"


@pytest.fixture
def books(actor, create_org):
    """Organisation Business avec BillFX et CountFX activés. Renvoie (owner, org_id, comptes par code)."""

    def _make(email="owner@compta.test", name="Compta SARL", modules=("billfx", "countfx")):
        owner = actor(email)
        org_id = create_org(owner, name)
        assert owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "business"},
                          format="json").status_code == 200
        for code in modules:
            assert owner.post(f"/api/v1/organizations/{org_id}/modules/{code}/activate/").status_code == 200
        process_pending()
        accounts = {}
        if "countfx" in modules:
            accounts = {a["code"]: a["id"] for a in owner.get(url(org_id, "accounts/")).json()}
        return owner, org_id, accounts

    return _make


@pytest.fixture
def ledger(books):
    return books()


def _journal(client, org_id, code):
    return next(j["id"] for j in client.get(url(org_id, "journals/")).json() if j["code"] == code)


def _entry(client, org_id, accounts, *, debit="1000", credit="1000", date=None, journal="OD", label="Apport"):
    r = client.post(url(org_id, "entries/"), {
        "journal_id": _journal(client, org_id, journal), "date": str(date or TODAY), "label": label,
        "lines": [{"account_id": accounts["521"], "debit": debit},
                  {"account_id": accounts["101"], "credit": credit}]}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def _posted(client, org_id, accounts, **kw):
    entry = _entry(client, org_id, accounts, **kw)
    r = client.post(url(org_id, f"entries/{entry['id']}/post/"))
    assert r.status_code == 200, r.content
    return r.json()


def _issue_invoice(client, org_id, contact_id, *, price="100000", tax="18", currency=None):
    payload = {"kind": "invoice", "contact_id": contact_id,
               "lines": [{"description": "Prestation", "quantity": "1", "unit_price": price, "tax_rate": tax}]}
    if currency:
        payload["currency"] = currency
    doc = client.post(bfx(org_id, "documents/"), payload, format="json").json()
    issued = client.post(bfx(org_id, f"documents/{doc['id']}/issue/")).json()
    process_pending()
    return issued


def _lines(entry):
    return sorted((line["account"]["code"], line["debit"], line["credit"]) for line in entry["lines"])


def _source_entry(client, org_id, source_type, reference):
    e = Entry.objects.get(organization_id=org_id, source_type=source_type, source_reference=reference)
    return client.get(url(org_id, f"entries/{e.id}/")).json()


# ------------------------------------------------------------------ Mise en place et accès
def test_module_required(books):
    owner, org_id, _ = books(modules=("billfx",))
    r = owner.get(url(org_id, "dashboard/"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "module_inactive"


def test_default_chart_and_journals(ledger):
    owner, org_id, accounts = ledger
    assert {"411", "401", "4431", "4452", "521", "552", "571", "706"} <= set(accounts)
    journals = {j["code"]: j for j in owner.get(url(org_id, "journals/")).json()}
    assert set(journals) == {"VT", "AC", "BQ", "CA", "MM", "OD"}
    assert journals["MM"]["treasury_account"]["code"] == "552"
    assert owner.get(url(org_id, "settings/")).json()["sales_account"]["code"] == "706"


def test_role_matrix(ledger, actor, add_member):
    owner, org_id, accounts = ledger
    manager, sales, accountant = actor("m@compta.test"), actor("s@compta.test"), actor("a@compta.test")
    for client, role in ((manager, "manager"), (sales, "sales"), (accountant, "accountant")):
        add_member(org_id, client, role)
    assert sales.get(url(org_id, "dashboard/")).status_code == 403
    assert manager.get(url(org_id, "reports/trial-balance/")).status_code == 200
    assert manager.post(url(org_id, "entries/"), {}, format="json").status_code == 403
    assert manager.get(url(org_id, "exports/entries.csv")).status_code == 403
    entry = _posted(accountant, org_id, accounts)
    assert manager.post(url(org_id, f"entries/{entry['id']}/reverse/"), {"date": str(TODAY)},
                        format="json").status_code == 403
    assert accountant.post(url(org_id, "accounts/"), {"code": "6281", "name": "Internet"},
                           format="json").status_code == 201


def test_non_member_and_other_org_get_404(ledger, books, actor):
    owner, org_id, accounts = ledger
    other, other_org, other_accounts = books("o@other.test", "Autre")
    foreign = _posted(other, other_org, other_accounts)
    assert actor("x@x.test").get(url(org_id, "entries/")).status_code == 404
    for method, path in (("get", f"entries/{foreign['id']}/"), ("post", f"entries/{foreign['id']}/post/"),
                         ("get", f"accounts/{other_accounts['521']}/ledger/"),
                         ("patch", f"accounts/{other_accounts['521']}/")):
        assert getattr(owner, method)(url(org_id, path), {}, format="json").status_code == 404, path
    # Un compte d'une autre organisation dans une ligne est traité comme inexistant
    r = owner.post(url(org_id, "entries/"), {
        "journal_id": _journal(owner, org_id, "OD"), "date": str(TODAY), "label": "Vol",
        "lines": [{"account_id": other_accounts["521"], "debit": "10"},
                  {"account_id": accounts["101"], "credit": "10"}]},
        format="json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "account_not_found"
    assert owner.get(url(org_id, "entries/")).json()["count"] == 0


# ------------------------------------------------------------------ Partie double et immuabilité
def test_entry_lifecycle_and_numbering(ledger):
    owner, org_id, accounts = ledger
    draft = _entry(owner, org_id, accounts, debit="1000", credit="900")  # brouillon déséquilibré accepté
    assert draft["status"] == "draft" and draft["number"] == "" and draft["is_balanced"] is False
    r = owner.post(url(org_id, f"entries/{draft['id']}/post/"))
    assert r.status_code == 400 and r.json()["error"]["details"]["difference"] == "100.00"
    fixed = owner.patch(url(org_id, f"entries/{draft['id']}/"), {"lines": [
        {"account_id": accounts["521"], "debit": "1000"}, {"account_id": accounts["101"], "credit": "1000"}]},
        format="json").json()
    assert fixed["is_balanced"] is True
    posted = owner.post(url(org_id, f"entries/{draft['id']}/post/")).json()
    assert posted["status"] == "posted" and posted["number"] == f"OD-{YEAR}-00001"
    assert _posted(owner, org_id, accounts)["number"] == f"OD-{YEAR}-00002"
    assert _posted(owner, org_id, accounts, journal="BQ")["number"] == f"BQ-{YEAR}-00001"

    r = owner.patch(url(org_id, f"entries/{posted['id']}/"), {"label": "Modif"}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "entry_locked"
    assert owner.delete(url(org_id, f"entries/{posted['id']}/")).status_code == 409
    assert owner.post(url(org_id, f"entries/{posted['id']}/post/")).status_code == 409
    assert AuditLog.objects.filter(organization_id=org_id, action="countfx.entry_posted").count() == 3


def test_deleted_draft_consumes_no_number(ledger):
    owner, org_id, accounts = ledger
    draft = _entry(owner, org_id, accounts)
    assert owner.delete(url(org_id, f"entries/{draft['id']}/")).status_code == 204
    assert _posted(owner, org_id, accounts)["number"] == f"OD-{YEAR}-00001"


@pytest.mark.parametrize("lines,code", [
    ([{"debit": "10", "credit": "10"}, {"credit": "10"}], "line_amount_invalid"),
    ([{"debit": "0"}, {"credit": "0"}], "line_amount_invalid"),
])
def test_line_rules(ledger, lines, code):
    owner, org_id, accounts = ledger
    payload_lines = [{"account_id": accounts["521"], **lines[0]}, {"account_id": accounts["101"], **lines[1]}]
    r = owner.post(url(org_id, "entries/"), {"journal_id": _journal(owner, org_id, "OD"), "date": str(TODAY),
                                             "label": "Test", "lines": payload_lines}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == code


@pytest.mark.parametrize("tamper", [{"status": "posted"}, {"number": "OD-1"}, {"total": "5"}, {"organization": "x"},
                                    {"source": "billfx"}])
def test_server_fields_cannot_be_injected(ledger, tamper):
    owner, org_id, accounts = ledger
    r = owner.post(url(org_id, "entries/"), {"journal_id": _journal(owner, org_id, "OD"), "date": str(TODAY),
                                             "label": "X", **tamper,
                                             "lines": [{"account_id": accounts["521"], "debit": "1"},
                                                       {"account_id": accounts["101"], "credit": "1"}]}, format="json")
    assert r.status_code == 400
    r = owner.post(url(org_id, "entries/"), {"journal_id": _journal(owner, org_id, "OD"), "date": str(TODAY),
                                             "label": "X", "lines": [{"account_id": accounts["521"], "debit": "-5"},
                                                                     {"account_id": accounts["101"], "credit": "1"}]},
                   format="json")
    assert r.status_code == 400


def test_inactive_account_blocks_posting(ledger):
    owner, org_id, accounts = ledger
    draft = _entry(owner, org_id, accounts)
    assert owner.patch(url(org_id, f"accounts/{accounts['101']}/"), {"is_active": False},
                       format="json").status_code == 200
    r = owner.post(url(org_id, f"entries/{draft['id']}/post/"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "account_inactive"


def test_account_management_rules(ledger):
    owner, org_id, accounts = ledger
    assert owner.post(url(org_id, "accounts/"), {"code": "411", "name": "Doublon"}, format="json").status_code == 409
    for bad in ("0411", "4", "41a", "12345678901"):
        assert owner.post(url(org_id, "accounts/"), {"code": bad, "name": "X"}, format="json").status_code == 400, bad
    r = owner.patch(url(org_id, f"accounts/{accounts['411']}/"), {"is_active": False}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "account_required"
    r = owner.patch(url(org_id, "settings/"), {"sales_account_id": accounts["601"]}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "account_invalid"
    assert owner.patch(url(org_id, "settings/"), {"sales_account_id": accounts["701"]},
                       format="json").json()["sales_account"]["code"] == "701"


# ------------------------------------------------------------------ Extournes
def test_reversal(ledger):
    owner, org_id, accounts = ledger
    entry = _posted(owner, org_id, accounts)
    r = owner.post(url(org_id, f"entries/{entry['id']}/reverse/"), {"date": str(TODAY)}, format="json")
    assert r.status_code == 201
    reversal = r.json()
    assert reversal["status"] == "posted" and reversal["reversal_of"]["id"] == entry["id"]
    assert _lines(reversal) == [("101", "1000.00", "0.00"), ("521", "0.00", "1000.00")]
    assert owner.get(url(org_id, f"entries/{entry['id']}/")).json()["reversed_by"]["id"] == reversal["id"]
    for target in (entry, reversal):
        r = owner.post(url(org_id, f"entries/{target['id']}/reverse/"), {"date": str(TODAY)}, format="json")
        assert r.status_code == 409 and r.json()["error"]["code"] == "already_reversed"
    other = _posted(owner, org_id, accounts)
    r = owner.post(url(org_id, f"entries/{other['id']}/reverse/"), {"date": str(TODAY - timedelta(days=1))},
                   format="json")
    assert r.json()["error"]["code"] == "invalid_dates"
    draft = _entry(owner, org_id, accounts)
    assert owner.post(url(org_id, f"entries/{draft['id']}/reverse/"), {"date": str(TODAY)},
                      format="json").status_code == 409
    assert AuditLog.objects.filter(action="countfx.entry_reversed", organization_id=org_id).exists()


# ------------------------------------------------------------------ Clôture
def test_period_lock(ledger, actor, add_member):
    owner, org_id, accounts = ledger
    accountant = actor("a@compta.test")
    add_member(org_id, accountant, "accountant")
    old = TODAY - timedelta(days=10)
    _posted(owner, org_id, accounts, date=old)
    draft = _entry(owner, org_id, accounts, date=old)
    lock = str(TODAY - timedelta(days=5))
    r = accountant.patch(url(org_id, "settings/"), {"lock_date": lock}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "drafts_in_period"
    owner.delete(url(org_id, f"entries/{draft['id']}/"))
    assert accountant.patch(url(org_id, "settings/"), {"lock_date": lock}, format="json").status_code == 200

    r = owner.post(url(org_id, "entries/"), {"journal_id": _journal(owner, org_id, "OD"), "date": str(old),
                                             "label": "Antidatée", "lines": [
                                                 {"account_id": accounts["521"], "debit": "1"},
                                                 {"account_id": accounts["101"], "credit": "1"}]}, format="json")
    assert r.status_code == 400 and r.json()["error"]["code"] == "period_locked"
    locked = Entry.objects.filter(organization_id=org_id, date=old).first()
    r = owner.post(url(org_id, f"entries/{locked.id}/reverse/"), {"date": str(old)}, format="json")
    assert r.json()["error"]["code"] == "period_locked"
    assert owner.post(url(org_id, f"entries/{locked.id}/reverse/"), {"date": str(TODAY)},
                      format="json").status_code == 201  # extourne datée dans la période ouverte : permise

    # Rouvrir une période : Owner uniquement ; jamais dans le futur
    r = accountant.patch(url(org_id, "settings/"), {"lock_date": None}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "period_reopen_forbidden"
    future = str(TODAY + timedelta(days=1))
    assert owner.patch(url(org_id, "settings/"), {"lock_date": future}, format="json").status_code == 400
    assert owner.patch(url(org_id, "settings/"), {"lock_date": None}, format="json").status_code == 200
    log = AuditLog.objects.filter(action="countfx.settings_updated", organization_id=org_id).order_by("-created_at")[0]
    assert log.metadata["before"]["lock_date"] == lock


# ------------------------------------------------------------------ Dépenses
def test_paid_expense_with_vat(ledger):
    owner, org_id, accounts = ledger
    r = owner.post(url(org_id, "expenses/"), {
        "date": str(TODAY), "label": "Fournitures", "supplier": "Librairie", "account_id": accounts["605"],
        "amount": "10000", "tax_amount": "1800", "payment_method": "mobile_money", "reference": "REC-12"},
        format="json")
    assert r.status_code == 201, r.content
    entry = r.json()
    assert entry["journal"]["code"] == "MM" and entry["status"] == "posted" and entry["total"] == "11800.00"
    assert _lines(entry) == [("4452", "1800.00", "0.00"), ("552", "0.00", "11800.00"), ("605", "10000.00", "0.00")]


def test_unpaid_expense_and_rules(ledger):
    owner, org_id, accounts = ledger
    base = {"date": str(TODAY), "label": "Loyer", "account_id": accounts["622"], "amount": "50000",
            "payment_method": "unpaid"}
    entry = owner.post(url(org_id, "expenses/"), base, format="json").json()
    assert entry["journal"]["code"] == "AC" and _lines(entry) == [("401", "0.00", "50000.00"),
                                                                    ("622", "50000.00", "0.00")]
    r = owner.post(url(org_id, "expenses/"), {**base, "account_id": accounts["706"]}, format="json")
    assert r.json()["error"]["code"] == "account_invalid"
    r = owner.post(url(org_id, "expenses/"), {**base, "date": str(TODAY + timedelta(days=1))}, format="json")
    assert r.json()["error"]["code"] == "invalid_dates"
    assert owner.post(url(org_id, "expenses/"), {**base, "amount": "0"}, format="json").status_code == 400


# ------------------------------------------------------------------ Écritures automatiques BillFX
def test_billfx_invoice_payment_void_and_credit_note(ledger, make_contact):
    owner, org_id, _ = ledger
    contact = make_contact(owner, org_id)
    invoice = _issue_invoice(owner, org_id, contact)
    sale = _source_entry(owner, org_id, "billfx.invoice", invoice["id"])
    assert sale["journal"]["code"] == "VT" and sale["reference"] == invoice["number"] and sale["source"] == "billfx"
    assert _lines(sale) == [("411", "118000.00", "0.00"), ("4431", "0.00", "18000.00"), ("706", "0.00", "100000.00")]

    payment = owner.post(bfx(org_id, f"documents/{invoice['id']}/payments/"),
                         {"amount": "18000", "method": "mobile_money", "paid_on": str(TODAY)}, format="json").json()
    process_pending()
    receipt = _source_entry(owner, org_id, "billfx.payment", payment["id"])
    assert receipt["journal"]["code"] == "MM"
    assert _lines(receipt) == [("411", "0.00", "18000.00"), ("552", "18000.00", "0.00")]

    owner.post(bfx(org_id, f"payments/{payment['id']}/void/"), {"reason": "Erreur"}, format="json")
    process_pending()
    void = _source_entry(owner, org_id, "billfx.payment_void", payment["id"])
    assert void["reversal_of"]["id"] == receipt["id"]
    assert _lines(void) == [("411", "18000.00", "0.00"), ("552", "0.00", "18000.00")]

    credit = owner.post(bfx(org_id, f"documents/{invoice['id']}/cancel/"), {"reason": "Erreur client"},
                        format="json").json()
    process_pending()
    avoir = _source_entry(owner, org_id, "billfx.credit_note", credit["id"])
    assert _lines(avoir) == [("411", "0.00", "118000.00"), ("4431", "18000.00", "0.00"), ("706", "100000.00", "0.00")]

    # Tout s'annule : créances, TVA et chiffre d'affaires reviennent à zéro, la balance est équilibrée
    d = owner.get(url(org_id, "dashboard/")).json()
    assert (d["receivables"], d["vat_due"], d["year"]["revenue"]) == ("0.00", "0.00", "0.00")
    assert owner.get(url(org_id, "reports/trial-balance/")).json()["balanced"] is True


def test_billfx_entries_cannot_be_reversed_manually(ledger, make_contact):
    owner, org_id, _ = ledger
    invoice = _issue_invoice(owner, org_id, make_contact(owner, org_id))
    sale = _source_entry(owner, org_id, "billfx.invoice", invoice["id"])
    r = owner.post(url(org_id, f"entries/{sale['id']}/reverse/"), {"date": str(TODAY)}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "entry_managed_by_billfx"


def test_billfx_events_are_idempotent(ledger, make_contact):
    owner, org_id, _ = ledger
    _issue_invoice(owner, org_id, make_contact(owner, org_id))
    event = OutboxEvent.objects.filter(event_type="invoice.created").latest("created_at")
    OutboxEvent.objects.filter(id=event.id).update(status=OutboxEvent.Status.PENDING)
    process_event_id(event.id)
    assert owner.post(url(org_id, "sync/billfx/")).json()["posted"] == 0
    assert Entry.objects.filter(organization_id=org_id, source="billfx").count() == 1


def test_foreign_currency_invoice_is_flagged_not_posted(ledger, make_contact):
    owner, org_id, _ = ledger
    _issue_invoice(owner, org_id, make_contact(owner, org_id), price="100", currency="EUR")
    assert Entry.objects.filter(organization_id=org_id, source="billfx").count() == 0
    items = owner.get(url(org_id, "unposted/")).json()
    assert len(items) == 1 and items[0]["reason"] == "foreign_currency" and items[0]["summary"]["currency"] == "EUR"
    assert owner.get(url(org_id, "dashboard/")).json()["unposted"] == 1
    assert owner.post(url(org_id, f"unposted/{items[0]['id']}/resolve/")).status_code == 204
    assert owner.get(url(org_id, "unposted/")).json() == []


def test_forged_payload_is_rejected(ledger):
    """Une charge utile incohérente (HT + TVA ≠ TTC) n'est jamais comptabilisée."""
    import uuid

    from apps.countfx.services import post_from_billfx
    from apps.organizations.models import Organization

    owner, org_id, _ = ledger
    org = Organization.objects.get(id=org_id)
    payload = {"document_id": str(uuid.uuid4()), "number": "FAC-X", "subtotal": "100", "tax_total": "18",
               "total": "1", "currency": "XOF", "issue_date": str(TODAY)}
    assert post_from_billfx(org, "invoice.created", payload) == "unposted"
    assert post_from_billfx(org, "payment.confirmed", {"payment_id": "pas-un-uuid"}) == "skipped"
    assert UnpostedEvent.objects.get(organization_id=org_id).reason == "incomplete_payload"


def test_no_entries_without_countfx(books, make_contact):
    owner, org_id, _ = books(modules=("billfx",))
    _issue_invoice(owner, org_id, make_contact(owner, org_id))
    assert Entry.objects.filter(organization_id=org_id).count() == 0


def test_activation_catches_up_billfx_history(books, make_contact):
    owner, org_id, _ = books(modules=("billfx",))
    contact = make_contact(owner, org_id)
    invoice = _issue_invoice(owner, org_id, contact)
    owner.post(bfx(org_id, f"documents/{invoice['id']}/payments/"),
               {"amount": "118000", "method": "cash", "paid_on": str(TODAY)}, format="json")
    process_pending()
    assert owner.post(f"/api/v1/organizations/{org_id}/modules/countfx/activate/").status_code == 200
    process_pending()
    sources = set(Entry.objects.filter(organization_id=org_id).values_list("source_type", flat=True))
    assert sources == {"billfx.invoice", "billfx.payment"}
    d = owner.get(url(org_id, "dashboard/")).json()
    assert d["receivables"] == "0.00" and d["treasury_total"] == "118000.00"


def test_closed_period_billfx_operation_goes_to_first_open_day(ledger, make_contact):
    owner, org_id, _ = ledger
    yesterday = TODAY - timedelta(days=1)
    contact = make_contact(owner, org_id)
    invoice = _issue_invoice(owner, org_id, contact)
    owner.patch(url(org_id, "settings/"), {"lock_date": str(yesterday)}, format="json")
    owner.post(bfx(org_id, f"documents/{invoice['id']}/payments/"),
               {"amount": "1000", "method": "cash", "paid_on": str(TODAY)}, format="json")
    process_pending()
    assert Entry.objects.get(organization_id=org_id, source_type="billfx.payment").date == TODAY


# ------------------------------------------------------------------ États
def test_reports(ledger):
    owner, org_id, accounts = ledger
    _posted(owner, org_id, accounts, debit="500000", credit="500000")  # apport en capital
    owner.post(url(org_id, "expenses/"), {"date": str(TODAY), "label": "Loyer", "account_id": accounts["622"],
                                          "amount": "100000", "payment_method": "bank_transfer"}, format="json")
    r = owner.post(url(org_id, "entries/"), {"journal_id": _journal(owner, org_id, "OD"), "date": str(TODAY),
                                             "label": "Vente comptant", "lines": [
                                                 {"account_id": accounts["571"], "debit": "250000"},
                                                 {"account_id": accounts["706"], "credit": "250000"}]}, format="json")
    owner.post(url(org_id, f"entries/{r.json()['id']}/post/"))

    income = owner.get(url(org_id, "reports/income-statement/")).json()
    assert (income["total_revenue"], income["total_expenses"], income["result"]) == ("250000.00", "100000.00",
                                                                                     "150000.00")
    tb = owner.get(url(org_id, "reports/trial-balance/")).json()
    assert tb["balanced"] is True and tb["totals"]["debit"] == "850000.00"
    bank = owner.get(url(org_id, f"accounts/{accounts['521']}/ledger/")).json()
    assert bank["opening_balance"] == "0.00" and bank["closing_balance"] == "400000.00"
    assert [line["balance"] for line in bank["lines"]] == ["500000.00", "400000.00"]
    d = owner.get(url(org_id, "dashboard/")).json()
    assert d["treasury_total"] == "650000.00" and d["month"]["result"] == "150000.00"
    for bad in ("from=2026-13-01", f"from={TODAY}&to={TODAY - timedelta(days=1)}", "from=1900-01-01"):
        assert owner.get(url(org_id, f"reports/trial-balance/?{bad}")).status_code == 400, bad


def test_drafts_are_excluded_from_reports(ledger):
    owner, org_id, accounts = ledger
    _entry(owner, org_id, accounts, debit="999", credit="999")
    assert owner.get(url(org_id, "reports/trial-balance/")).json()["accounts"] == []


# ------------------------------------------------------------------ Export
def test_csv_export_is_safe_and_audited(ledger):
    owner, org_id, accounts = ledger
    _posted(owner, org_id, accounts, label='=HYPERLINK("http://evil.test","clic")')
    r = owner.get(url(org_id, "exports/entries.csv"))
    assert r.status_code == 200 and r["Content-Type"].startswith("text/csv")
    assert "attachment" in r["Content-Disposition"]
    text = r.content.decode("utf-8-sig")
    assert text.splitlines()[0].startswith("JournalCode;JournalLib;EcritureNum")
    assert "'=HYPERLINK" in text and ";=HYPERLINK" not in text
    assert "1000,00" in text
    assert AuditLog.objects.filter(action="countfx.exported", organization_id=org_id).exists()


# ------------------------------------------------------------------ Contrat front/back
def test_web_forms_payloads(ledger):
    """Charges utiles exactement comme les formulaires React les envoient."""
    owner, org_id, accounts = ledger
    r = owner.post(url(org_id, "entries/"), {
        "journal_id": _journal(owner, org_id, "OD"), "date": str(TODAY), "label": "Apport", "reference": "",
        "lines": [{"account_id": accounts["521"], "label": "", "debit": "1500", "credit": "0"},
                  {"account_id": accounts["101"], "label": "Capital", "debit": "0", "credit": "1500"}]}, format="json")
    assert r.status_code == 201, r.json()
    r = owner.post(url(org_id, "expenses/"), {
        "date": str(TODAY), "label": "Carburant", "supplier": "", "account_id": accounts["618"], "amount": "20000",
        "tax_amount": "0", "payment_method": "cash", "reference": ""}, format="json")
    assert r.status_code == 201, r.json()
    assert len(r.json()["lines"]) == 2  # pas de ligne de TVA à zéro
