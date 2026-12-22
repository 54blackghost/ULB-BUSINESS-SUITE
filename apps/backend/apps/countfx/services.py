"""
Services CountFX — règles comptables.

Garanties (testées dans tests/test_countfx.py) :
- une écriture validée est ÉQUILIBRÉE, comporte au moins deux lignes, n'utilise que des comptes
  actifs de l'organisation, et devient IMMUABLE ;
- numérotation sans trou par journal et par année, attribuée sous verrou dans la transaction de
  validation ;
- aucune écriture datée à ou avant la date de clôture ; rouvrir une période est réservé à l'Owner ;
- les écritures automatiques (BillFX) sont idempotentes (clé source_type + source_reference),
  revérifiées (devise, cohérence HT + TVA = TTC) et ne se contre-passent que depuis BillFX.

La comptabilité est commune à l'organisation : pas de visibilité « mes écritures ».
"""

from __future__ import annotations

import logging
from datetime import date as date_type
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit.services import record
from apps.events.publisher import publish
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from . import chart
from .models import Account, CountFXSettings, Entry, EntryLine, EntrySequence, Journal, UnpostedEvent

logger = logging.getLogger("ulb.countfx")
MAX_LINES = 200
ZERO = Decimal("0")
TREASURY_CODES = (chart.BANK, chart.MOBILE_MONEY, chart.CASH)
# Comptes indispensables aux automatismes : ni désactivables ni supprimables.
REQUIRED_CODES = {chart.CUSTOMERS, chart.SUPPLIERS, chart.VAT_COLLECTED, chart.VAT_DEDUCTIBLE, *TREASURY_CODES}


def today_for(organization) -> date_type:
    return timezone.localdate(timezone=ZoneInfo(organization.timezone))


# --------------------------------------------------------------------------- #
# Mise en place (idempotente)
# --------------------------------------------------------------------------- #
def ensure_setup(organization) -> None:
    """Crée le plan comptable, les journaux et les paramètres par défaut s'ils manquent."""
    if CountFXSettings.objects.filter(organization=organization).exists():
        return
    with transaction.atomic():
        existing = set(Account.objects.filter(organization=organization).values_list("code", flat=True))
        Account.objects.bulk_create([Account(organization=organization, code=code, name=name, is_system=True)
                                     for code, name in chart.DEFAULT_ACCOUNTS if code not in existing])
        accounts = {a.code: a for a in Account.objects.filter(organization=organization)}
        existing_j = set(Journal.objects.filter(organization=organization).values_list("code", flat=True))
        Journal.objects.bulk_create([
            Journal(organization=organization, code=code, name=name, kind=kind, is_system=True,
                    treasury_account=accounts.get(account) if account else None)
            for code, name, kind, account in chart.DEFAULT_JOURNALS if code not in existing_j])
        try:
            with transaction.atomic():
                CountFXSettings.objects.create(organization=organization,
                                               sales_account=accounts.get(chart.DEFAULT_SALES))
        except IntegrityError:
            pass  # créé au même instant par une autre requête


def get_settings(organization, *, lock: bool = False) -> CountFXSettings:
    ensure_setup(organization)
    qs = CountFXSettings.objects.select_related("sales_account")
    if lock:
        qs = qs.select_for_update(of=("self",))
    return qs.get(organization=organization)


def get_account(organization, account_id=None, *, code: str | None = None) -> Account:
    ensure_setup(organization)
    qs = Account.objects.filter(organization=organization)
    account = qs.filter(code=code).first() if code else qs.filter(id=account_id).first()
    if account is None:
        raise NotFoundError("Compte introuvable.", code="account_not_found")
    return account


def get_journal(organization, journal_id=None, *, code: str | None = None) -> Journal:
    ensure_setup(organization)
    qs = Journal.objects.select_related("treasury_account").filter(organization=organization)
    journal = qs.filter(code=code).first() if code else qs.filter(id=journal_id).first()
    if journal is None:
        raise NotFoundError("Journal introuvable.", code="journal_not_found")
    return journal


# --------------------------------------------------------------------------- #
# Plan comptable
# --------------------------------------------------------------------------- #
def search_accounts(organization, *, q: str = "", account_class: str = "", active_only: bool = False):
    ensure_setup(organization)
    qs = Account.objects.filter(organization=organization)
    if account_class.isdigit() and len(account_class) == 1:
        qs = qs.filter(code__startswith=account_class)
    if active_only:
        qs = qs.filter(is_active=True)
    q = (q or "").strip()[:100]
    if q:
        qs = qs.filter(code__startswith=q) if q.isdigit() else qs.filter(name__icontains=q)
    return qs


def create_account(membership, data: dict, request=None) -> Account:
    org = membership.organization
    ensure_setup(org)
    if Account.objects.filter(organization=org, code=data["code"]).exists():
        raise ConflictError("Ce numéro de compte existe déjà.", code="account_exists")
    account = Account(organization=org, code=data["code"], name=data["name"])
    account.full_clean()
    account.save()
    record("countfx.account_created", actor=membership.user, organization=org, resource_type="countfx_account",
           resource_id=account.id, metadata={"code": account.code, "name": account.name}, request=request)
    return account


def update_account(membership, account: Account, data: dict, request=None) -> Account:
    if data.get("is_active") is False and account.code in REQUIRED_CODES:
        raise ConflictError("Ce compte est utilisé par les écritures automatiques.", code="account_required")
    if data.get("is_active") is False and get_settings(account.organization).sales_account_id == account.id:
        raise ConflictError("Ce compte est le compte de ventes des factures.", code="account_required")
    for field, value in data.items():
        setattr(account, field, value)
    account.full_clean()
    account.save()
    record("countfx.account_updated", actor=membership.user, organization=account.organization,
           resource_type="countfx_account", resource_id=account.id, metadata={"code": account.code, **{
               k: str(v) for k, v in data.items()}}, request=request)
    return account


# --------------------------------------------------------------------------- #
# Paramètres et clôture
# --------------------------------------------------------------------------- #
@transaction.atomic
def update_settings(membership, data: dict, request=None) -> CountFXSettings:
    org = membership.organization
    settings_obj = get_settings(org, lock=True)
    before = {"lock_date": str(settings_obj.lock_date) if settings_obj.lock_date else None}
    if "lock_date" in data:
        new = data["lock_date"]
        if new and new > today_for(org):
            raise DomainError("La date de clôture ne peut pas être dans le futur.", code="lock_date_invalid")
        reopening = settings_obj.lock_date and (new is None or new < settings_obj.lock_date)
        if reopening and membership.role.slug != "owner":
            raise ForbiddenError("Seul le propriétaire (Owner) peut rouvrir une période clôturée.",
                                 code="period_reopen_forbidden")
        if new and Entry.objects.filter(organization=org, status=Entry.Status.DRAFT, date__lte=new).exists():
            raise ConflictError("Des brouillons sont datés dans la période à clôturer : validez-les ou "
                                "supprimez-les d'abord.", code="drafts_in_period")
        settings_obj.lock_date = new
    if "fiscal_year_start_month" in data:
        settings_obj.fiscal_year_start_month = data["fiscal_year_start_month"]
    if "sales_account_id" in data:
        account = get_account(org, data["sales_account_id"])
        if account.account_class != 7 or not account.is_active:
            raise DomainError("Le compte de ventes doit être un compte actif de classe 7.", code="account_invalid")
        settings_obj.sales_account = account
    settings_obj.full_clean()
    settings_obj.save()
    record("countfx.settings_updated", actor=membership.user, organization=org, resource_type="countfx_settings",
           resource_id=settings_obj.id, metadata={"before": before, "fields": sorted(data),
                                                  "lock_date": str(settings_obj.lock_date)}, request=request)
    return settings_obj


def _assert_open(settings_obj: CountFXSettings, entry_date) -> None:
    if settings_obj.lock_date and entry_date <= settings_obj.lock_date:
        raise DomainError(f"La période est clôturée jusqu'au {settings_obj.lock_date:%d/%m/%Y}.",
                          code="period_locked", details={"lock_date": str(settings_obj.lock_date)})


def _first_open_date(settings_obj: CountFXSettings, entry_date):
    """Écritures automatiques : une opération tombant dans une période close est passée au 1er jour ouvert."""
    from datetime import timedelta

    if settings_obj.lock_date and entry_date <= settings_obj.lock_date:
        return settings_obj.lock_date + timedelta(days=1)
    return entry_date


# --------------------------------------------------------------------------- #
# Écritures
# --------------------------------------------------------------------------- #
def entries(organization):
    return Entry.objects.filter(organization=organization).select_related("journal", "posted_by", "created_by")


def get_entry(organization, entry_id, *, lock: bool = False) -> Entry:
    qs = entries(organization).filter(id=entry_id)
    if lock:
        qs = qs.select_for_update(of=("self",))
    entry = qs.first()
    if entry is None:
        raise NotFoundError("Écriture introuvable.", code="entry_not_found")
    return entry


def _next_number(organization, journal: Journal, year: int) -> str:
    seq = EntrySequence.objects.select_for_update().filter(journal=journal, year=year).first()
    if seq is None:
        try:
            with transaction.atomic():
                seq = EntrySequence.objects.create(organization=organization, journal=journal, year=year)
        except IntegrityError:
            seq = EntrySequence.objects.select_for_update().get(journal=journal, year=year)
    seq.last_number += 1
    seq.save(update_fields=["last_number"])
    return f"{journal.code}-{year}-{seq.last_number:05d}"


def _resolve_lines(organization, lines_data: list[dict]) -> list[dict]:
    """Valide les lignes saisies : comptes de l'organisation, montants positifs, un seul côté renseigné."""
    if len(lines_data) > MAX_LINES:
        raise DomainError(f"{MAX_LINES} lignes maximum.", code="too_many_lines")
    accounts = {str(a.id): a for a in Account.objects.filter(
        organization=organization, id__in=[d["account_id"] for d in lines_data])}
    resolved = []
    for position, data in enumerate(lines_data):
        account = accounts.get(str(data["account_id"]))
        if account is None:  # compte d'une autre organisation => inexistant
            raise NotFoundError("Compte introuvable.", code="account_not_found", details={"line": position})
        debit, credit = data.get("debit") or ZERO, data.get("credit") or ZERO
        if (debit > 0) == (credit > 0):
            raise DomainError("Chaque ligne porte soit un débit, soit un crédit.", code="line_amount_invalid",
                              details={"line": position})
        resolved.append({"account": account, "label": data.get("label", ""), "debit": debit, "credit": credit})
    return resolved


def _write_lines(entry: Entry, lines: list[dict]) -> None:
    entry.lines.all().delete()
    EntryLine.objects.bulk_create([
        EntryLine(organization_id=entry.organization_id, entry=entry, position=i, account=line["account"],
                  label=line.get("label", "")[:200], debit=line["debit"], credit=line["credit"])
        for i, line in enumerate(lines)])
    entry.total = sum((line["debit"] for line in lines), ZERO)


def _assert_balanced(lines) -> None:
    debit = sum((line["debit"] for line in lines), ZERO)
    credit = sum((line["credit"] for line in lines), ZERO)
    if len(lines) < 2 or debit <= 0:
        raise DomainError("Une écriture comporte au moins deux lignes et un montant positif.", code="entry_empty")
    if debit != credit:
        raise DomainError("L'écriture n'est pas équilibrée.", code="entry_unbalanced",
                          details={"debit": str(debit), "credit": str(credit), "difference": str(debit - credit)})


@transaction.atomic
def create_entry(membership, data: dict) -> Entry:
    org = membership.organization
    settings_obj = get_settings(org)
    _assert_open(settings_obj, data["date"])
    journal = get_journal(org, data["journal_id"])
    lines = _resolve_lines(org, data["lines"])
    entry = Entry.objects.create(organization=org, journal=journal, date=data["date"], label=data["label"],
                                 reference=data.get("reference", ""), created_by=membership.user)
    _write_lines(entry, lines)
    entry.save(update_fields=["total", "updated_at"])
    return entry


def _assert_draft(entry: Entry) -> None:
    if entry.status != Entry.Status.DRAFT:
        raise ConflictError("Une écriture validée est définitive : contre-passez-la pour la corriger.",
                            code="entry_locked")


@transaction.atomic
def update_entry(membership, entry: Entry, data: dict) -> Entry:
    _assert_draft(entry)
    org = membership.organization
    settings_obj = get_settings(org)
    data = dict(data)
    if "journal_id" in data:
        entry.journal = get_journal(org, data.pop("journal_id"))
    lines = data.pop("lines", None)
    for field, value in data.items():
        setattr(entry, field, value)
    _assert_open(settings_obj, entry.date)
    if lines is not None:
        _write_lines(entry, _resolve_lines(org, lines))
    entry.save()
    return entry


@transaction.atomic
def delete_entry(membership, entry: Entry) -> None:
    _assert_draft(entry)
    entry.delete()


def _post(entry: Entry, settings_obj: CountFXSettings, actor) -> None:
    lines = [{"account": line.account, "debit": line.debit, "credit": line.credit} for line in
             entry.lines.select_related("account")]
    _assert_balanced(lines)
    inactive = [line["account"].code for line in lines if not line["account"].is_active]
    if inactive:
        raise DomainError("L'écriture utilise des comptes désactivés.", code="account_inactive",
                          details={"accounts": inactive})
    _assert_open(settings_obj, entry.date)
    entry.number = _next_number(entry.organization, entry.journal, entry.date.year)
    entry.status = Entry.Status.POSTED
    entry.posted_at = timezone.now()
    entry.posted_by = actor
    entry.save()


@transaction.atomic
def post_entry(membership, entry: Entry, request=None) -> Entry:
    _assert_draft(entry)
    settings_obj = get_settings(entry.organization, lock=True)  # sérialise avec une clôture simultanée
    _post(entry, settings_obj, membership.user)
    record("countfx.entry_posted", actor=membership.user, organization=entry.organization,
           resource_type="countfx_entry", resource_id=entry.id,
           metadata={"number": entry.number, "total": str(entry.total)}, request=request)
    return entry


def _create_posted(organization, *, journal: Journal, entry_date, label: str, reference: str, lines: list[dict],
                   source: str, source_type: str = "", source_reference=None, actor=None,
                   reversal_of: Entry | None = None, settings_obj: CountFXSettings | None = None) -> Entry:
    settings_obj = settings_obj or get_settings(organization, lock=True)
    _assert_balanced(lines)
    entry = Entry.objects.create(organization=organization, journal=journal, date=entry_date, label=label[:200],
                                 reference=reference[:100], source=source, source_type=source_type,
                                 source_reference=source_reference, reversal_of=reversal_of, created_by=actor)
    _write_lines(entry, lines)
    _post(entry, settings_obj, actor)
    return entry


@transaction.atomic
def reverse_entry(membership, entry: Entry, entry_date, request=None) -> Entry:
    """Contre-passation : écriture inverse validée, liée à l'originale. Renvoie l'extourne."""
    if entry.status != Entry.Status.POSTED:
        raise ConflictError("Seule une écriture validée se contre-passe ; un brouillon se supprime.",
                            code="invalid_status")
    if entry.source == Entry.Source.BILLFX:
        raise ConflictError("Cette écriture provient de BillFX : corrigez la facture (avoir) ou annulez le paiement.",
                            code="entry_managed_by_billfx")
    if entry.reversal_of_id or Entry.objects.filter(reversal_of=entry).exists():
        raise ConflictError("Cette écriture est déjà une extourne ou a déjà été contre-passée.",
                            code="already_reversed")
    if entry_date < entry.date:
        raise DomainError("L'extourne ne peut pas précéder l'écriture d'origine.", code="invalid_dates")
    settings_obj = get_settings(entry.organization, lock=True)
    _assert_open(settings_obj, entry_date)
    lines = [{"account": line.account, "label": line.label, "debit": line.credit, "credit": line.debit}
             for line in entry.lines.select_related("account")]
    reversal = _create_posted(entry.organization, journal=entry.journal, entry_date=entry_date,
                              label=f"Extourne {entry.number} — {entry.label}", reference=entry.number, lines=lines,
                              source=Entry.Source.REVERSAL, actor=membership.user, reversal_of=entry,
                              settings_obj=settings_obj)
    record("countfx.entry_reversed", actor=membership.user, organization=entry.organization,
           resource_type="countfx_entry", resource_id=entry.id,
           metadata={"number": entry.number, "reversal": reversal.number, "total": str(entry.total)}, request=request)
    return reversal


# --------------------------------------------------------------------------- #
# Dépense (saisie simplifiée)
# --------------------------------------------------------------------------- #
@transaction.atomic
def record_expense(membership, data: dict, request=None) -> Entry:
    """
    Dépense en une saisie, validée immédiatement :
        payée   : D 6xx/2xx (HT) + D 4452 (TVA) / C trésorerie (TTC)   — journal de trésorerie
        à payer : D 6xx/2xx (HT) + D 4452 (TVA) / C 401 Fournisseurs   — journal des achats
    """
    org = membership.organization
    settings_obj = get_settings(org, lock=True)
    _assert_open(settings_obj, data["date"])
    if data["date"] > today_for(org):
        raise DomainError("Une dépense ne peut pas être datée dans le futur.", code="invalid_dates")
    account = get_account(org, data["account_id"])
    if account.account_class not in (2, 6) or not account.is_active:
        raise DomainError("Choisissez un compte actif de charges (classe 6) ou d'immobilisation (classe 2).",
                          code="account_invalid")
    amount, tax = data["amount"], data.get("tax_amount") or ZERO
    method = data["payment_method"]
    if method == "unpaid":
        journal = get_journal(org, code=chart.PURCHASES_JOURNAL)
        counterpart = get_account(org, code=chart.SUPPLIERS)
    else:
        journal = get_journal(org, code=chart.PAYMENT_JOURNALS[method])
        counterpart = journal.treasury_account
    supplier = data.get("supplier", "")
    label = f"{data['label']} — {supplier}" if supplier else data["label"]
    lines = [{"account": account, "label": label, "debit": amount, "credit": ZERO}]
    if tax > 0:
        lines.append({"account": get_account(org, code=chart.VAT_DEDUCTIBLE), "label": "TVA récupérable",
                      "debit": tax, "credit": ZERO})
    lines.append({"account": counterpart, "label": label, "debit": ZERO, "credit": amount + tax})
    entry = _create_posted(org, journal=journal, entry_date=data["date"], label=label,
                           reference=data.get("reference", ""), lines=lines, source=Entry.Source.EXPENSE,
                           actor=membership.user, settings_obj=settings_obj)
    record("countfx.expense_recorded", actor=membership.user, organization=org, resource_type="countfx_entry",
           resource_id=entry.id, metadata={"number": entry.number, "total": str(entry.total), "account": account.code},
           request=request)
    publish("expense.recorded", {"entry_id": str(entry.id), "number": entry.number, "amount": str(amount + tax),
                                 "date": str(entry.date)}, organization_id=org.id)
    return entry


# --------------------------------------------------------------------------- #
# Écritures automatiques depuis BillFX (événements)
# --------------------------------------------------------------------------- #
BILLFX_EVENTS = ("invoice.created", "credit_note.issued", "payment.confirmed", "payment.voided")


def _money(payload: dict, key: str) -> Decimal | None:
    try:
        value = Decimal(str(payload.get(key)))
    except (InvalidOperation, TypeError, ValueError):
        return None
    return value if value.is_finite() and value >= 0 else None


def _date(payload: dict, key: str):
    try:
        return date_type.fromisoformat(str(payload.get(key)))
    except (TypeError, ValueError):
        return None


def _unposted(organization, event_type: str, reference, reason: str, payload: dict) -> str:
    UnpostedEvent.objects.get_or_create(organization=organization, event_type=event_type, source_reference=reference,
                                        defaults={"reason": reason, "payload": payload})
    return "unposted"


@transaction.atomic
def post_from_billfx(organization, event_type: str, payload: dict) -> str:
    """
    Comptabilise un événement BillFX. Renvoie "posted", "skipped" (déjà fait / sans objet) ou "unposted".
    Idempotent : rejouer un événement ne crée jamais de doublon.
    """
    import uuid

    ref_key = "payment_id" if event_type.startswith("payment.") else "document_id"
    try:
        reference = uuid.UUID(str(payload.get(ref_key)))
    except ValueError:
        return "skipped"
    source_type = {"invoice.created": "billfx.invoice", "credit_note.issued": "billfx.credit_note",
                   "payment.confirmed": "billfx.payment", "payment.voided": "billfx.payment_void"}[event_type]
    if Entry.objects.filter(organization=organization, source_type=source_type, source_reference=reference).exists():
        return "skipped"
    if payload.get("currency") != organization.default_currency:
        return _unposted(organization, event_type, reference, UnpostedEvent.Reason.FOREIGN_CURRENCY, payload)

    settings_obj = get_settings(organization, lock=True)
    acc = lambda code: get_account(organization, code=code)  # noqa: E731
    customer = (payload.get("customer_name") or "")[:80]
    number = (payload.get("number") or payload.get("invoice_number") or "")[:30]

    if event_type in ("invoice.created", "credit_note.issued"):
        subtotal, tax, total = _money(payload, "subtotal"), _money(payload, "tax_total"), _money(payload, "total")
        issue_date = _date(payload, "issue_date")
        if None in (subtotal, tax, total, issue_date) or subtotal + tax != total or total <= 0:
            return _unposted(organization, event_type, reference, UnpostedEvent.Reason.INCOMPLETE_PAYLOAD, payload)
        sales = settings_obj.sales_account or acc(chart.DEFAULT_SALES)
        is_invoice = event_type == "invoice.created"
        label = f"{'Facture' if is_invoice else 'Avoir'} {number} — {customer}".strip(" —")
        # Facture : D 411 (TTC) / C ventes (HT) + C 4431 (TVA). Avoir : l'écriture inverse.
        def line(account, value, *, debit: bool) -> dict:
            if not is_invoice:
                debit = not debit
            return {"account": account, "label": label, "debit": value if debit else ZERO,
                    "credit": ZERO if debit else value}

        lines = [line(acc(chart.CUSTOMERS), total, debit=True), line(sales, subtotal, debit=False),
                 line(acc(chart.VAT_COLLECTED), tax, debit=False)]
        lines = [row for row in lines if row["debit"] > 0 or row["credit"] > 0]
        _create_posted(organization, journal=get_journal(organization, code=chart.SALES_JOURNAL),
                       entry_date=_first_open_date(settings_obj, issue_date), label=label, reference=number,
                       lines=lines, source=Entry.Source.BILLFX, source_type=source_type, source_reference=reference,
                       settings_obj=settings_obj)
        return "posted"

    if event_type == "payment.confirmed":
        amount, paid_on = _money(payload, "amount"), _date(payload, "paid_on")
        journal_code = chart.PAYMENT_JOURNALS.get(payload.get("method"))
        if amount is None or amount <= 0 or paid_on is None or journal_code is None:
            return _unposted(organization, event_type, reference, UnpostedEvent.Reason.INCOMPLETE_PAYLOAD, payload)
        journal = get_journal(organization, code=journal_code)
        label = f"Règlement {number}"
        lines = [{"account": journal.treasury_account, "label": label, "debit": amount, "credit": ZERO},
                 {"account": acc(chart.CUSTOMERS), "label": label, "debit": ZERO, "credit": amount}]
        _create_posted(organization, journal=journal, entry_date=_first_open_date(settings_obj, paid_on),
                       label=label, reference=number, lines=lines, source=Entry.Source.BILLFX,
                       source_type=source_type, source_reference=reference, settings_obj=settings_obj)
        return "posted"

    # payment.voided : extourne de l'écriture du paiement
    original = Entry.objects.filter(organization=organization, source_type="billfx.payment",
                                    source_reference=reference, status=Entry.Status.POSTED).first()
    if original is None:
        return _unposted(organization, event_type, reference, UnpostedEvent.Reason.ORIGINAL_MISSING, payload)
    lines = [{"account": line.account, "label": line.label, "debit": line.credit, "credit": line.debit}
             for line in original.lines.select_related("account")]
    _create_posted(organization, journal=original.journal,
                   entry_date=_first_open_date(settings_obj, max(today_for(organization), original.date)),
                   label=f"Annulation règlement {original.reference} — {payload.get('reason', '')}"[:200],
                   reference=original.number, lines=lines, source=Entry.Source.BILLFX, source_type=source_type,
                   source_reference=reference, reversal_of=original, settings_obj=settings_obj)
    return "posted"


def import_billfx_history(organization) -> dict:
    """
    Rattrapage : comptabilise les événements BillFX passés de l'organisation (lus dans l'Outbox, qui
    conserve l'historique), par exemple quand CountFX est activé après BillFX. Idempotent.
    """
    from apps.events.models import OutboxEvent

    counts = {"posted": 0, "skipped": 0, "unposted": 0}
    events = (OutboxEvent.objects.filter(organization_id=organization.id, event_type__in=BILLFX_EVENTS)
              .order_by("created_at").values_list("event_type", "payload"))
    for event_type, payload in events.iterator():
        counts[post_from_billfx(organization, event_type, payload)] += 1
    return counts


def resolve_unposted(membership, unposted_id) -> UnpostedEvent:
    item = UnpostedEvent.objects.filter(organization=membership.organization, id=unposted_id,
                                        resolved_at__isnull=True).first()
    if item is None:
        raise NotFoundError("Élément introuvable.", code="not_found")
    item.resolved_at = timezone.now()
    item.resolved_by = membership.user
    item.save(update_fields=["resolved_at", "resolved_by"])
    return item


def balance_of(organization, code_prefix: str, *, until=None) -> Decimal:
    """Solde débiteur (débit − crédit) cumulé des comptes commençant par `code_prefix`."""
    qs = EntryLine.objects.filter(organization=organization, entry__status=Entry.Status.POSTED,
                                  account__code__startswith=code_prefix)
    if until:
        qs = qs.filter(entry__date__lte=until)
    agg = qs.aggregate(d=Sum("debit"), c=Sum("credit"))
    return (agg["d"] or ZERO) - (agg["c"] or ZERO)
