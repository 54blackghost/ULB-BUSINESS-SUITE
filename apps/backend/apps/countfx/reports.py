"""
États comptables CountFX, calculés uniquement sur les écritures VALIDÉES.

Convention (en l'absence d'écritures de clôture / d'à-nouveaux en V1) :
- comptes de bilan (classes 1 à 5) : soldes CUMULÉS depuis l'origine jusqu'à la date de fin ;
- comptes de gestion (classes 6 à 9) : mouvements de la PÉRIODE demandée uniquement.
"""

from __future__ import annotations

import csv
import io
from datetime import date as date_type
from decimal import Decimal

from django.db.models import Q, Sum

from common.spreadsheet import safe_cell

from . import chart
from .models import Account, Entry, EntryLine, Journal, UnpostedEvent
from .services import ZERO, balance_of, get_settings, today_for

LEDGER_LIMIT = 2000


def amount(value) -> str:
    return str(Decimal(value or 0).quantize(Decimal("0.01")))


def fiscal_year_start(day: date_type, start_month: int) -> date_type:
    year = day.year if day.month >= start_month else day.year - 1
    return date_type(year, start_month, 1)


def default_period(organization) -> tuple[date_type, date_type]:
    today = today_for(organization)
    return fiscal_year_start(today, get_settings(organization).fiscal_year_start_month), today


def _posted_lines(organization):
    return EntryLine.objects.filter(organization=organization, entry__status=Entry.Status.POSTED)


def _period_filter(date_from, date_to) -> Q:
    """Bilan : cumul jusqu'à date_to ; gestion : uniquement [date_from, date_to]."""
    balance_sheet = Q(account__code__regex=r"^[1-5]") & Q(entry__date__lte=date_to)
    management = Q(account__code__regex=r"^[6-9]") & Q(entry__date__gte=date_from, entry__date__lte=date_to)
    return balance_sheet | management


def trial_balance(organization, date_from, date_to) -> dict:
    rows = (_posted_lines(organization).filter(_period_filter(date_from, date_to))
            .values("account_id", "account__code", "account__name")
            .annotate(debit=Sum("debit"), credit=Sum("credit")).order_by("account__code"))
    result, totals = [], {"debit": ZERO, "credit": ZERO, "balance_debit": ZERO, "balance_credit": ZERO}
    for row in rows:
        debit, credit = row["debit"] or ZERO, row["credit"] or ZERO
        solde = debit - credit
        line = {"account_id": str(row["account_id"]), "code": row["account__code"], "name": row["account__name"],
                "debit": debit, "credit": credit, "balance_debit": max(solde, ZERO),
                "balance_credit": max(-solde, ZERO)}
        for key in totals:
            totals[key] += line[key]
        result.append({k: amount(v) if isinstance(v, Decimal) else v for k, v in line.items()})
    return {"date_from": str(date_from), "date_to": str(date_to), "accounts": result,
            "totals": {k: amount(v) for k, v in totals.items()},
            "balanced": totals["debit"] == totals["credit"]}


def ledger(organization, account: Account, date_from, date_to) -> dict:
    """Grand livre d'un compte : solde d'ouverture, mouvements avec solde progressif."""
    lines = _posted_lines(organization).filter(account=account)
    if account.account_class >= 6:  # compte de gestion : l'exercice repart de zéro
        opening_from = fiscal_year_start(date_from, get_settings(organization).fiscal_year_start_month)
        opening_qs = lines.filter(entry__date__gte=opening_from, entry__date__lt=date_from)
    else:
        opening_qs = lines.filter(entry__date__lt=date_from)
    agg = opening_qs.aggregate(d=Sum("debit"), c=Sum("credit"))
    opening = (agg["d"] or ZERO) - (agg["c"] or ZERO)

    movements = (lines.filter(entry__date__gte=date_from, entry__date__lte=date_to)
                 .select_related("entry", "entry__journal")
                 .order_by("entry__date", "entry__posted_at", "entry__created_at", "position"))
    running, rows = opening, []
    total_debit = total_credit = ZERO
    for line in movements[:LEDGER_LIMIT]:
        running += line.debit - line.credit
        total_debit += line.debit
        total_credit += line.credit
        rows.append({"entry_id": str(line.entry_id), "date": str(line.entry.date), "number": line.entry.number,
                     "journal": line.entry.journal.code, "label": line.label or line.entry.label,
                     "reference": line.entry.reference, "debit": amount(line.debit), "credit": amount(line.credit),
                     "balance": amount(running)})
    return {"account": {"id": str(account.id), "code": account.code, "name": account.name},
            "date_from": str(date_from), "date_to": str(date_to), "opening_balance": amount(opening),
            "lines": rows, "total_debit": amount(total_debit), "total_credit": amount(total_credit),
            "closing_balance": amount(running), "truncated": movements.count() > LEDGER_LIMIT}


def income_statement(organization, date_from, date_to) -> dict:
    rows = (_posted_lines(organization).filter(entry__date__gte=date_from, entry__date__lte=date_to,
                                               account__code__regex=r"^[67]")
            .values("account__code", "account__name").annotate(debit=Sum("debit"), credit=Sum("credit"))
            .order_by("account__code"))
    revenue, expenses = [], []
    total_revenue = total_expenses = ZERO
    for row in rows:
        debit, credit = row["debit"] or ZERO, row["credit"] or ZERO
        if row["account__code"].startswith("7"):
            value = credit - debit
            total_revenue += value
            revenue.append({"code": row["account__code"], "name": row["account__name"], "amount": amount(value)})
        else:
            value = debit - credit
            total_expenses += value
            expenses.append({"code": row["account__code"], "name": row["account__name"], "amount": amount(value)})
    return {"date_from": str(date_from), "date_to": str(date_to), "revenue": revenue, "expenses": expenses,
            "total_revenue": amount(total_revenue), "total_expenses": amount(total_expenses),
            "result": amount(total_revenue - total_expenses)}


def dashboard(organization) -> dict:
    today = today_for(organization)
    month_start = today.replace(day=1)
    year_start = fiscal_year_start(today, get_settings(organization).fiscal_year_start_month)
    month = income_statement(organization, month_start, today)
    year = income_statement(organization, year_start, today)
    treasury = []
    for journal in (Journal.objects.filter(organization=organization, kind=Journal.Kind.TREASURY)
                    .select_related("treasury_account").order_by("code")):
        if journal.treasury_account:
            treasury.append({"journal": journal.code, "name": journal.name, "account": journal.treasury_account.code,
                             "balance": amount(balance_of(organization, journal.treasury_account.code, until=today))})
    vat_due = -balance_of(organization, chart.VAT_COLLECTED) - balance_of(organization, chart.VAT_DEDUCTIBLE)
    return {
        "currency": organization.default_currency,
        "month": {"revenue": month["total_revenue"], "expenses": month["total_expenses"], "result": month["result"]},
        "year": {"date_from": str(year_start), "revenue": year["total_revenue"], "expenses": year["total_expenses"],
                 "result": year["result"]},
        "treasury": treasury,
        "treasury_total": amount(sum((Decimal(t["balance"]) for t in treasury), ZERO)),
        "receivables": amount(balance_of(organization, chart.CUSTOMERS)),
        "payables": amount(-balance_of(organization, chart.SUPPLIERS)),
        "vat_due": amount(vat_due),
        "drafts": Entry.objects.filter(organization=organization, status=Entry.Status.DRAFT).count(),
        "unposted": UnpostedEvent.objects.filter(organization=organization, resolved_at__isnull=True).count(),
        "lock_date": str(get_settings(organization).lock_date or "") or None,
    }


# --------------------------------------------------------------------------- #
# Export CSV (format inspiré du Fichier des Écritures Comptables)
# --------------------------------------------------------------------------- #
CSV_HEADER = ["JournalCode", "JournalLib", "EcritureNum", "EcritureDate", "CompteNum", "CompteLib", "PieceRef",
              "EcritureLib", "Debit", "Credit", "ValidDate"]


def export_entries_csv(organization, date_from, date_to) -> str:
    lines = (_posted_lines(organization).filter(entry__date__gte=date_from, entry__date__lte=date_to)
             .select_related("entry", "entry__journal", "account")
             .order_by("entry__date", "entry__journal__code", "entry__number", "position"))
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(CSV_HEADER)
    for line in lines.iterator():
        e = line.entry
        writer.writerow([safe_cell(v) for v in (
            e.journal.code, e.journal.name, e.number, e.date.strftime("%Y%m%d"), line.account.code,
            line.account.name, e.reference, line.label or e.label, amount(line.debit).replace(".", ","),
            amount(line.credit).replace(".", ","), e.posted_at.strftime("%Y%m%d") if e.posted_at else "")])
    return buffer.getvalue()
