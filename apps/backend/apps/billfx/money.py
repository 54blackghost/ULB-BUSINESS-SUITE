"""
Calcul des montants BillFX — fonctions pures, sans base de données.

- Arithmétique en `Decimal` uniquement (jamais de float pour de l'argent).
- Arrondi « au demi supérieur » (ROUND_HALF_UP), le plus courant sur les factures.
- Arrondi à la précision de la devise : le franc CFA (XOF, XAF) et plusieurs devises
  africaines n'ont pas de subdivision utilisée, on arrondit donc à l'unité.
- L'arrondi se fait PAR LIGNE, puis les totaux sont la somme des lignes : le total
  imprimé est toujours égal à la somme des montants imprimés.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

# Devises sans décimales en usage courant (ISO 4217, exposant 0).
ZERO_DECIMAL_CURRENCIES = frozenset({"XOF", "XAF", "GNF", "KMF", "RWF", "BIF", "DJF", "UGX", "JPY", "KRW", "VND",
                                     "CLP", "PYG", "ISK"})
HUNDRED = Decimal("100")


def quantum(currency: str) -> Decimal:
    return Decimal("1") if currency in ZERO_DECIMAL_CURRENCIES else Decimal("0.01")


def round_money(amount: Decimal, currency: str) -> Decimal:
    return Decimal(amount).quantize(quantum(currency), rounding=ROUND_HALF_UP)


def compute_line(*, quantity: Decimal, unit_price: Decimal, discount_percent: Decimal, tax_rate: Decimal,
                 currency: str) -> dict:
    gross = Decimal(quantity) * Decimal(unit_price)
    subtotal = round_money(gross * (HUNDRED - Decimal(discount_percent)) / HUNDRED, currency)
    tax_amount = round_money(subtotal * Decimal(tax_rate) / HUNDRED, currency)
    return {"subtotal": subtotal, "tax_amount": tax_amount, "total": subtotal + tax_amount}


def compute_totals(lines: list[dict]) -> dict:
    """`lines` : résultats de compute_line. Renvoie sous-total HT, total des taxes et total TTC."""
    subtotal = sum((line["subtotal"] for line in lines), Decimal("0"))
    tax_total = sum((line["tax_amount"] for line in lines), Decimal("0"))
    return {"subtotal": subtotal, "tax_total": tax_total, "total": subtotal + tax_total}


def tax_breakdown(lines) -> list[dict]:
    """Récapitulatif par taux de taxe (mention attendue sur une facture). `lines` : objets ou dicts."""
    by_rate: dict[Decimal, dict] = {}
    for line in lines:
        get = line.get if isinstance(line, dict) else lambda k, _l=line: getattr(_l, k)
        rate = Decimal(get("tax_rate"))
        row = by_rate.setdefault(rate, {"rate": rate, "base": Decimal("0"), "amount": Decimal("0")})
        row["base"] += Decimal(get("subtotal"))
        row["amount"] += Decimal(get("tax_amount"))
    # format "f" : évite la notation scientifique de normalize() (Decimal("100").normalize() == 1E+2)
    return [{"rate": format(r["rate"].normalize(), "f"), "base": str(r["base"]), "amount": str(r["amount"])}
            for r in sorted(by_rate.values(), key=lambda r: r["rate"])]
