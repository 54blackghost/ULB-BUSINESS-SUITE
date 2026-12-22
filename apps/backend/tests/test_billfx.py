"""BillFX : cycle de vie, numérotation sans trou, calculs serveur, immuabilité, paiements, avoirs,
visibilité par rôle, intégrité multi-tenant, quotas et interconnexion avec RelanceFX."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.billfx import money
from apps.billfx.models import Document
from apps.events.models import OutboxEvent
from apps.events.publisher import process_event_id, process_pending
from apps.subscriptions.models import PlanModule, Subscription

YEAR = timezone.localdate().year


def url(org_id, path=""):
    return f"/api/v1/organizations/{org_id}/billfx/{path}"


@pytest.fixture
def billing_org(actor, create_org):
    """Organisation en essai Business avec BillFX et RelanceFX activés. Renvoie (owner, org_id)."""

    def _make(email="owner@bill.test", name="Facture SARL", modules=("billfx", "relancefx")):
        owner = actor(email)
        org_id = create_org(owner, name)
        assert owner.post(f"/api/v1/organizations/{org_id}/subscription/checkout/", {"plan_code": "business"},
                          format="json").status_code == 200
        for code in modules:
            assert owner.post(f"/api/v1/organizations/{org_id}/modules/{code}/activate/").status_code == 200
        return owner, org_id

    return _make


@pytest.fixture
def bill(billing_org, make_contact):
    owner, org_id = billing_org()
    return owner, org_id, make_contact(owner, org_id)


LINE = {"description": "Site vitrine", "quantity": "1", "unit_price": "100000", "tax_rate": "18"}


def _doc(client, org_id, contact_id, kind="invoice", lines=None, **extra):
    r = client.post(url(org_id, "documents/"), {"kind": kind, "contact_id": contact_id, "lines": lines or [LINE],
                                                **extra}, format="json")
    assert r.status_code == 201, r.content
    return r.json()


def _issued(client, org_id, contact_id, **extra):
    doc = _doc(client, org_id, contact_id, **extra)
    r = client.post(url(org_id, f"documents/{doc['id']}/issue/"))
    assert r.status_code == 200, r.content
    return r.json()


def _pay(client, org_id, doc_id, amount, **extra):
    return client.post(url(org_id, f"documents/{doc_id}/payments/"),
                       {"amount": amount, "method": "mobile_money", "paid_on": str(timezone.localdate()), **extra},
                       format="json")


# ------------------------------------------------------------------ Calculs (fonctions pures)
def test_money_rounding_follows_currency():
    xof = money.compute_line(quantity=Decimal("3"), unit_price=Decimal("1000"), discount_percent=Decimal("10"),
                             tax_rate=Decimal("18"), currency="XOF")
    assert xof == {"subtotal": Decimal("2700"), "tax_amount": Decimal("486"), "total": Decimal("3186")}
    # 333,33… arrondi à l'unité en XOF, au centime en EUR
    assert money.compute_line(quantity=Decimal("1"), unit_price=Decimal("1000"), discount_percent=Decimal("0"),
                              tax_rate=Decimal("33.333"), currency="XOF")["tax_amount"] == Decimal("333")
    eur = money.compute_line(quantity=Decimal("1.5"), unit_price=Decimal("9.99"), discount_percent=Decimal("0"),
                             tax_rate=Decimal("20"), currency="EUR")
    assert eur == {"subtotal": Decimal("14.99"), "tax_amount": Decimal("3.00"), "total": Decimal("17.99")}


def test_tax_breakdown_has_no_scientific_notation():
    rows = money.tax_breakdown([{"tax_rate": Decimal("100.00"), "subtotal": Decimal("10"), "tax_amount": Decimal("10")},
                                {"tax_rate": Decimal("18.00"), "subtotal": Decimal("5"), "tax_amount": Decimal("1")}])
    assert [r["rate"] for r in rows] == ["18", "100"]


# ------------------------------------------------------------------ Accès
def test_module_must_be_active(billing_org, make_contact):
    owner, org_id = billing_org(modules=("relancefx",))
    r = owner.get(url(org_id, "documents/"))
    assert r.status_code == 403 and r.json()["error"]["code"] == "module_inactive"


def test_contacts_available_with_billfx_only(billing_org):
    owner, org_id = billing_org(modules=("billfx",))
    assert owner.get(f"/api/v1/organizations/{org_id}/contacts/").status_code == 200


def test_role_matrix(bill, actor, add_member):
    owner, org_id, contact_id = bill
    marketer, employee, accountant = actor("mk@bill.test"), actor("em@bill.test"), actor("ac@bill.test")
    add_member(org_id, marketer, "marketer")
    add_member(org_id, employee, "employee")
    add_member(org_id, accountant, "accountant")
    assert marketer.get(url(org_id, "documents/")).status_code == 403
    assert employee.get(url(org_id, "stats/")).status_code == 403
    assert accountant.patch(url(org_id, "settings/"), {"footer": "Merci"}, format="json").status_code == 200
    assert owner.get(url(org_id, "settings/")).json()["footer"] == "Merci"


def test_non_member_gets_404(bill, actor):
    _, org_id, _ = bill
    assert actor("intrus@x.test").get(url(org_id, "documents/")).status_code == 404


# ------------------------------------------------------------------ Devis -> facture
def test_quote_lifecycle_and_conversion(bill):
    owner, org_id, contact_id = bill
    quote = _doc(owner, org_id, contact_id, kind="quote")
    assert quote["status"] == "draft" and quote["number"] == f"DEV-{YEAR}-00001"
    assert quote["valid_until"] == str(timezone.localdate() + timedelta(days=30))
    assert quote["total"] == "118000.00" and quote["tax_breakdown"] == [
        {"rate": "18", "base": "100000.00", "amount": "18000.00"}]

    sent = owner.post(url(org_id, f"documents/{quote['id']}/send/")).json()
    assert sent["status"] == "sent" and sent["customer"]["name"] == "Awa Koné"
    assert owner.post(url(org_id, f"documents/{quote['id']}/send/")).status_code == 409

    invoice = owner.post(url(org_id, f"documents/{quote['id']}/convert/")).json()
    assert invoice["kind"] == "invoice" and invoice["status"] == "draft" and invoice["number"] == ""
    assert invoice["related_document"]["id"] == quote["id"] and invoice["total"] == "118000.00"
    detail = owner.get(url(org_id, f"documents/{quote['id']}/")).json()
    assert detail["status"] == "accepted" and detail["derived_documents"][0]["id"] == invoice["id"]
    r = owner.post(url(org_id, f"documents/{quote['id']}/convert/"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "quote_already_converted"


def test_declined_quote_cannot_be_invoiced(bill):
    owner, org_id, contact_id = bill
    quote = _doc(owner, org_id, contact_id, kind="quote")
    assert owner.post(url(org_id, f"documents/{quote['id']}/decline/")).json()["status"] == "declined"
    assert owner.post(url(org_id, f"documents/{quote['id']}/convert/")).status_code == 409
    assert owner.post(url(org_id, f"documents/{quote['id']}/accept/")).status_code == 409


def test_actions_check_document_kind(bill):
    owner, org_id, contact_id = bill
    quote = _doc(owner, org_id, contact_id, kind="quote")
    invoice = _doc(owner, org_id, contact_id)
    for doc, action in ((quote, "issue"), (invoice, "send")):
        r = owner.post(url(org_id, f"documents/{doc['id']}/{action}/"))
        assert r.json()["error"]["code"] == "invalid_document_kind", action


# ------------------------------------------------------------------ Numérotation
def test_invoice_numbering_is_sequential_and_gapless(bill):
    owner, org_id, contact_id = bill
    draft = _doc(owner, org_id, contact_id)
    assert draft["number"] == "" and draft["issue_date"] is None
    # Un brouillon supprimé ne consomme aucun numéro
    assert owner.delete(url(org_id, f"documents/{draft['id']}/")).status_code == 204
    first = _issued(owner, org_id, contact_id)
    second = _issued(owner, org_id, contact_id)
    assert [first["number"], second["number"]] == [f"FAC-{YEAR}-00001", f"FAC-{YEAR}-00002"]
    assert first["issue_date"] == str(timezone.localdate())
    assert first["due_date"] == str(timezone.localdate() + timedelta(days=30))


def test_failed_issue_consumes_no_number(bill):
    owner, org_id, contact_id = bill
    bad = _doc(owner, org_id, contact_id, due_date=str(timezone.localdate() - timedelta(days=3)))
    r = owner.post(url(org_id, f"documents/{bad['id']}/issue/"))
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_dates"
    assert _issued(owner, org_id, contact_id)["number"] == f"FAC-{YEAR}-00001"


def test_numbering_is_per_organization_and_uses_prefix(bill, billing_org, make_contact):
    owner, org_id, contact_id = bill
    other, other_org = billing_org("o@other.test", "Autre")
    assert owner.patch(url(org_id, "settings/"), {"invoice_prefix": "INV"}, format="json").status_code == 200
    assert _issued(owner, org_id, contact_id)["number"] == f"INV-{YEAR}-00001"
    assert _issued(other, other_org, make_contact(other, other_org))["number"] == f"FAC-{YEAR}-00001"


def test_settings_validation(bill):
    owner, org_id, _ = bill
    for payload in ({"invoice_prefix": "fac/../"}, {"invoice_prefix": "AB", "quote_prefix": "AB"},
                    {"default_tax_rate": "150"}, {"organization": "x"}):
        assert owner.patch(url(org_id, "settings/"), payload, format="json").status_code == 400, payload


# ------------------------------------------------------------------ Calculs et validation
def test_amounts_are_computed_by_server(bill):
    owner, org_id, contact_id = bill
    doc = _doc(owner, org_id, contact_id, lines=[
        {"description": "Carte", "quantity": "3", "unit_price": "1000", "discount_percent": "10", "tax_rate": "18"},
        {"description": "Livraison", "quantity": "1", "unit_price": "2000", "tax_rate": "0"}])
    assert (doc["subtotal"], doc["tax_total"], doc["total"]) == ("4700.00", "486.00", "5186.00")
    assert [line["total"] for line in doc["lines"]] == ["3186.00", "2000.00"]


@pytest.mark.parametrize("tamper", [{"total": "1"}, {"status": "paid"}, {"number": "FAC-1"}, {"amount_paid": "9"},
                                    {"organization": "x"}])
def test_server_fields_cannot_be_injected(bill, tamper):
    owner, org_id, contact_id = bill
    r = owner.post(url(org_id, "documents/"), {"kind": "invoice", "contact_id": contact_id, "lines": [LINE], **tamper},
                   format="json")
    assert r.status_code == 400


def test_line_validation(bill):
    owner, org_id, contact_id = bill
    for lines in ([], [{**LINE, "quantity": "0"}], [{**LINE, "unit_price": "-5"}], [{**LINE, "tax_rate": "101"}],
                  [{**LINE, "subtotal": "1"}], [{"quantity": "1", "unit_price": "10"}]):
        r = owner.post(url(org_id, "documents/"), {"kind": "invoice", "contact_id": contact_id, "lines": lines},
                       format="json")
        assert r.status_code == 400, lines
    r = owner.post(url(org_id, "documents/"), {"kind": "credit_note", "contact_id": contact_id, "lines": [LINE]},
                   format="json")
    assert r.status_code == 400  # un avoir ne se crée que par l'annulation d'une facture


def test_product_prefills_line(bill):
    owner, org_id, contact_id = bill
    product = owner.post(url(org_id, "products/"), {"name": "Maintenance", "unit": "mois", "unit_price": "25000",
                                                    "tax_rate": "18"}, format="json").json()
    doc = _doc(owner, org_id, contact_id, lines=[{"product_id": product["id"], "quantity": "2"}])
    line = doc["lines"][0]
    assert (line["description"], line["unit"], line["unit_price"], line["total"]) == (
        "Maintenance", "mois", "25000.00", "59000.00")
    owner.patch(url(org_id, f"products/{product['id']}/"), {"is_archived": True}, format="json")
    r = owner.post(url(org_id, "documents/"), {"kind": "invoice", "contact_id": contact_id,
                                               "lines": [{"product_id": product["id"], "quantity": "1"}]},
                   format="json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "product_not_found"


# ------------------------------------------------------------------ Immuabilité
def test_issued_invoice_is_immutable(bill):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    r = owner.patch(url(org_id, f"documents/{invoice['id']}/"), {"notes": "modif"}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "document_locked"
    assert owner.delete(url(org_id, f"documents/{invoice['id']}/")).status_code == 409
    assert owner.post(url(org_id, f"documents/{invoice['id']}/issue/")).status_code == 409


def test_snapshot_freezes_customer_at_issue(bill):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    owner.patch(f"/api/v1/organizations/{org_id}/contacts/{contact_id}/", {"first_name": "Nouveau"}, format="json")
    assert owner.get(url(org_id, f"documents/{invoice['id']}/")).json()["customer"]["name"] == "Awa Koné"
    draft = _doc(owner, org_id, contact_id)
    assert draft["customer"]["name"].startswith("Nouveau")  # un brouillon suit les données actuelles


def test_draft_update_recomputes_and_currency_change(bill):
    owner, org_id, contact_id = bill
    doc = _doc(owner, org_id, contact_id, lines=[{**LINE, "unit_price": "10.5", "tax_rate": "0"}], currency="EUR")
    assert doc["total"] == "10.50"
    doc = owner.patch(url(org_id, f"documents/{doc['id']}/"), {"currency": "XOF"}, format="json").json()
    assert doc["currency"] == "XOF" and doc["total"] == "11.00"  # arrondi à l'unité en XOF


# ------------------------------------------------------------------ Multi-tenant
def test_cannot_use_references_of_another_org(bill, billing_org, make_contact):
    owner, org_id, contact_id = bill
    other, other_org = billing_org("x@other.test", "Autre")
    foreign_contact = make_contact(other, other_org)
    foreign_product = other.post(url(other_org, "products/"), {"name": "X", "unit_price": "1"}, format="json").json()
    foreign_doc = _issued(other, other_org, foreign_contact)

    r = owner.post(url(org_id, "documents/"), {"kind": "invoice", "contact_id": foreign_contact, "lines": [LINE]},
                   format="json")
    assert r.status_code == 404 and r.json()["error"]["code"] == "contact_not_found"
    r = owner.post(url(org_id, "documents/"), {"kind": "invoice", "contact_id": contact_id,
                                               "lines": [{"product_id": foreign_product["id"], "quantity": "1"}]},
                   format="json")
    assert r.status_code == 404
    for path in ("", "payments/", "issue/", "duplicate/"):
        method = owner.get if path in ("", "payments/") else owner.post
        assert method(url(org_id, f"documents/{foreign_doc['id']}/{path}")).status_code == 404, path
    assert _pay(owner, org_id, foreign_doc["id"], "1").status_code == 404
    assert owner.patch(url(org_id, f"products/{foreign_product['id']}/"), {"name": "Y"},
                       format="json").status_code == 404
    other_owner = billing_org("y@other.test", "Tierce")[0]
    assert owner.get(url(org_id, "documents/")).json()["count"] == 0 and other_owner is not None


def test_owner_must_be_member_with_access(bill, actor, add_member):
    owner, org_id, contact_id = bill
    outsider, marketer = actor("out@x.test"), actor("mk@bill.test")
    add_member(org_id, marketer, "marketer")
    for user, code in ((outsider, "assignee_invalid"), (marketer, "assignee_no_access")):
        r = owner.post(url(org_id, "documents/"), {"kind": "quote", "contact_id": contact_id, "lines": [LINE],
                                                   "owner_id": str(user.user.id)}, format="json")
        assert r.status_code == 400 and r.json()["error"]["code"] == code


# ------------------------------------------------------------------ Visibilité
def test_sales_only_see_their_own_documents(bill, actor, add_member):
    owner, org_id, contact_id = bill
    s1, s2, accountant = actor("s1@bill.test"), actor("s2@bill.test"), actor("ac@bill.test")
    for client, role in ((s1, "sales"), (s2, "sales"), (accountant, "accountant")):
        add_member(org_id, client, role)
    invoice = _issued(s1, org_id, contact_id)
    assert s2.get(url(org_id, "documents/")).json()["count"] == 0
    assert s2.get(url(org_id, f"documents/{invoice['id']}/")).status_code == 404
    assert s2.post(url(org_id, f"documents/{invoice['id']}/duplicate/")).status_code == 404
    assert accountant.get(url(org_id, "documents/")).json()["count"] == 1
    r = s1.post(url(org_id, "documents/"), {"kind": "quote", "contact_id": contact_id, "lines": [LINE],
                                            "owner_id": str(s2.user.id)}, format="json")
    assert r.status_code == 403 and r.json()["error"]["code"] == "assign_forbidden"
    # Les paiements suivent la visibilité de la facture
    assert _pay(accountant, org_id, invoice["id"], "1000").status_code == 201
    assert s2.get(url(org_id, "payments/")).json()["count"] == 0
    assert s1.get(url(org_id, "payments/")).json()["count"] == 1


# ------------------------------------------------------------------ Paiements
def test_payment_flow(bill):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)  # 118 000
    r = _pay(owner, org_id, invoice["id"], "18000", reference="OM-123")
    assert r.status_code == 201
    doc = owner.get(url(org_id, f"documents/{invoice['id']}/")).json()
    assert (doc["status"], doc["amount_paid"], doc["balance_due"]) == ("partially_paid", "18000.00", "100000.00")

    r = _pay(owner, org_id, invoice["id"], "100001")
    assert r.status_code == 400 and r.json()["error"]["code"] == "payment_exceeds_balance"
    r = _pay(owner, org_id, invoice["id"], "10", paid_on=str(timezone.localdate() + timedelta(days=2)))
    assert r.json()["error"]["code"] == "payment_date_invalid"
    assert _pay(owner, org_id, invoice["id"], "100000").status_code == 201
    doc = owner.get(url(org_id, f"documents/{invoice['id']}/")).json()
    assert doc["status"] == "paid" and doc["paid_at"] is not None
    assert _pay(owner, org_id, invoice["id"], "1").json()["error"]["code"] == "invalid_status"

    events = list(OutboxEvent.objects.filter(event_type="payment.confirmed").values_list("payload", flat=True))
    assert len(events) == 2 and events[0]["invoice_number"] == invoice["number"]
    assert OutboxEvent.objects.filter(event_type="invoice.paid").count() == 1


def test_payment_on_draft_or_quote_refused(bill):
    owner, org_id, contact_id = bill
    draft = _doc(owner, org_id, contact_id)
    quote = _doc(owner, org_id, contact_id, kind="quote")
    assert _pay(owner, org_id, draft["id"], "1").json()["error"]["code"] == "invalid_status"
    assert _pay(owner, org_id, quote["id"], "1").json()["error"]["code"] == "invalid_document_kind"


def test_void_payment_restores_balance(bill, actor, add_member):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    payment = _pay(owner, org_id, invoice["id"], "118000").json()
    sales = actor("s@bill.test")
    add_member(org_id, sales, "sales")
    assert sales.post(url(org_id, f"payments/{payment['id']}/void/"), {"reason": "Erreur"},
                      format="json").status_code == 403
    r = owner.post(url(org_id, f"payments/{payment['id']}/void/"), {"reason": "Chèque rejeté"}, format="json")
    assert r.status_code == 200 and r.json()["voided_at"]
    doc = owner.get(url(org_id, f"documents/{invoice['id']}/")).json()
    assert (doc["status"], doc["amount_paid"], doc["paid_at"]) == ("issued", "0.00", None)
    assert owner.post(url(org_id, f"payments/{payment['id']}/void/"), {"reason": "Encore"},
                      format="json").status_code == 409
    assert owner.get(url(org_id, "payments/")).json()["count"] == 0
    assert owner.get(url(org_id, "payments/?voided=true")).json()["count"] == 1


def test_sales_cannot_record_payment(bill, actor, add_member):
    owner, org_id, contact_id = bill
    sales = actor("s@bill.test")
    add_member(org_id, sales, "sales")
    invoice = _issued(sales, org_id, contact_id)
    assert _pay(sales, org_id, invoice["id"], "10").status_code == 403


# ------------------------------------------------------------------ Annulation (avoir)
def test_cancel_invoice_issues_credit_note(bill):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    r = owner.post(url(org_id, f"documents/{invoice['id']}/cancel/"), {"reason": "Erreur de client"}, format="json")
    assert r.status_code == 201
    credit = r.json()
    assert credit["kind"] == "credit_note" and credit["status"] == "issued"
    assert credit["number"] == f"AV-{YEAR}-00001" and credit["total"] == invoice["total"]
    assert credit["related_document"]["id"] == invoice["id"]
    doc = owner.get(url(org_id, f"documents/{invoice['id']}/")).json()
    assert doc["status"] == "cancelled" and doc["cancel_reason"] == "Erreur de client"
    assert owner.post(url(org_id, f"documents/{invoice['id']}/cancel/"), {"reason": "bis"},
                      format="json").status_code == 409
    assert owner.post(url(org_id, f"documents/{credit['id']}/duplicate/")).status_code == 400
    assert AuditLog.objects.filter(action="billfx.invoice_cancelled", organization_id=org_id).exists()


def test_cancel_refused_with_payments_or_without_permission(bill, actor, add_member):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    _pay(owner, org_id, invoice["id"], "1000")
    r = owner.post(url(org_id, f"documents/{invoice['id']}/cancel/"), {"reason": "Annulation"}, format="json")
    assert r.status_code == 409 and r.json()["error"]["code"] == "invoice_has_payments"
    sales = actor("s@bill.test")
    add_member(org_id, sales, "sales")
    own = _issued(sales, org_id, contact_id)
    assert sales.post(url(org_id, f"documents/{own['id']}/cancel/"), {"reason": "Annulation"},
                      format="json").status_code == 403


# ------------------------------------------------------------------ Quotas, audit, statistiques
def test_monthly_invoice_quota(bill):
    owner, org_id, contact_id = bill
    sub = Subscription.objects.get(organization_id=org_id, status__in=["trialing", "active"])
    PlanModule.objects.filter(plan=sub.plan, module__code="billfx").update(limits={"max_invoices_per_month": 1})
    _issued(owner, org_id, contact_id)
    draft = _doc(owner, org_id, contact_id)
    r = owner.post(url(org_id, f"documents/{draft['id']}/issue/"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "quota_reached"
    assert owner.get(url(org_id, f"documents/{draft['id']}/")).json()["number"] == ""


def test_sensitive_actions_are_audited(bill):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    payment = _pay(owner, org_id, invoice["id"], "1000").json()
    owner.post(url(org_id, f"payments/{payment['id']}/void/"), {"reason": "Doublon"}, format="json")
    actions = set(AuditLog.objects.filter(organization_id=org_id).values_list("action", flat=True))
    assert {"billfx.invoice_issued", "billfx.payment_recorded", "billfx.payment_voided"} <= actions


def test_stats_and_overdue_filter(bill):
    owner, org_id, contact_id = bill
    late = _issued(owner, org_id, contact_id)
    Document.objects.filter(id=late["id"]).update(due_date=timezone.localdate() - timedelta(days=1))
    _issued(owner, org_id, contact_id)
    _doc(owner, org_id, contact_id)  # brouillon
    sent = _doc(owner, org_id, contact_id, kind="quote")
    owner.post(url(org_id, f"documents/{sent['id']}/send/"))
    _pay(owner, org_id, late["id"], "18000")

    s = owner.get(url(org_id, "stats/")).json()
    assert s["outstanding"] == {"count": 2, "amount": "218000.00"}
    assert s["overdue"] == {"count": 1, "amount": "100000.00"}
    assert s["invoiced_this_month"]["amount"] == "236000.00"
    assert s["collected_this_month"] == "18000.00"
    assert s["pending_quotes"]["count"] == 1 and s["drafts"] == 1
    overdue = owner.get(url(org_id, "documents/?overdue=true")).json()
    assert overdue["count"] == 1 and overdue["results"][0]["is_overdue"] is True


def test_duplicate_creates_fresh_draft(bill):
    owner, org_id, contact_id = bill
    invoice = _issued(owner, org_id, contact_id)
    copy = owner.post(url(org_id, f"documents/{invoice['id']}/duplicate/")).json()
    assert copy["status"] == "draft" and copy["number"] == "" and copy["total"] == invoice["total"]
    assert copy["id"] != invoice["id"]


# ------------------------------------------------------------------ Interconnexion RelanceFX -> BillFX
def _win_lead(owner, org_id, contact_id, value="250000"):
    rfx = f"/api/v1/organizations/{org_id}/relancefx/"
    lead = owner.post(f"{rfx}leads/", {"contact_id": contact_id, "title": "Équipement boutique", "value": value},
                      format="json").json()
    won = next(s for s in owner.get(f"{rfx}stages/").json() if s["kind"] == "won")
    assert owner.post(f"{rfx}leads/{lead['id']}/move/", {"stage_id": won["id"]}, format="json").status_code == 200
    process_pending()  # traitement de l'outbox (comme `process_outbox` en production)
    return lead


def test_won_lead_prepares_draft_quote(bill):
    owner, org_id, contact_id = bill
    lead = _win_lead(owner, org_id, contact_id)
    docs = owner.get(url(org_id, f"documents/?source_reference={lead['id']}")).json()
    assert docs["count"] == 1
    quote = owner.get(url(org_id, f"documents/{docs['results'][0]['id']}/")).json()
    assert (quote["kind"], quote["status"], quote["source"]) == ("quote", "draft", "relancefx")
    assert quote["lines"][0]["description"] == "Équipement boutique" and quote["subtotal"] == "250000.00"
    assert quote["owner"]["id"] == str(owner.user.id)

    # Idempotent : rejouer l'événement ne crée pas de second devis
    event = OutboxEvent.objects.filter(event_type="lead.converted").latest("created_at")
    OutboxEvent.objects.filter(id=event.id).update(status=OutboxEvent.Status.PENDING)
    process_event_id(event.id)
    assert Document.objects.filter(source_reference=lead["id"]).count() == 1


def test_won_lead_without_billfx_does_nothing(billing_org, make_contact):
    owner, org_id = billing_org(modules=("relancefx",))
    _win_lead(owner, org_id, make_contact(owner, org_id))
    assert Document.objects.filter(organization_id=org_id).count() == 0


def test_forged_lead_event_cannot_target_another_org(bill, billing_org, make_contact):
    """Un événement d'une organisation ne peut pas créer de devis avec le contact d'une autre."""
    from apps.billfx.services import draft_quote_from_lead
    from apps.organizations.models import Organization

    owner, org_id, _ = bill
    other, other_org = billing_org("x@other.test", "Autre")
    foreign_contact = make_contact(other, other_org)
    org = Organization.objects.get(id=org_id)
    import uuid
    assert draft_quote_from_lead(org, {"lead_id": str(uuid.uuid4()), "contact_id": foreign_contact,
                                       "value": "10", "owner_id": str(other.user.id)}) is None
    assert Document.objects.filter(organization_id=org_id).count() == 0


# ------------------------------------------------------------------ Contrat front/back
def test_web_editor_payloads(bill):
    """Charges utiles exactement comme l'éditeur React les envoie (nombres saisis en texte)."""
    owner, org_id, contact_id = bill
    created = owner.post(url(org_id, "documents/"), {
        "kind": "quote", "contact_id": contact_id, "currency": "XOF", "valid_until": None, "notes": "", "terms": "",
        "lines": [{"product_id": None, "description": "Audit", "quantity": "1", "unit": "", "unit_price": "50000",
                   "discount_percent": "0", "tax_rate": "18"}]}, format="json")
    assert created.status_code == 201, created.json()
    doc_id = created.json()["id"]
    edited = owner.patch(url(org_id, f"documents/{doc_id}/"), {
        "contact_id": contact_id, "currency": "XOF", "issue_date": str(timezone.localdate()),
        "valid_until": str(timezone.localdate() + timedelta(days=15)), "due_date": None, "notes": "Merci",
        "terms": "50 % à la commande",
        "lines": [{"product_id": None, "description": "Audit", "quantity": "2", "unit": "jour",
                   "unit_price": "50000", "discount_percent": "5", "tax_rate": "18"}]}, format="json")
    assert edited.status_code == 200, edited.json()
    assert edited.json()["total"] == "112100.00"
    payment_form = {"amount": "1000", "method": "cash", "paid_on": str(timezone.localdate()), "reference": "",
                    "notes": ""}
    invoice = _issued(owner, org_id, contact_id)
    assert owner.post(url(org_id, f"documents/{invoice['id']}/payments/"), payment_form,
                      format="json").status_code == 201
