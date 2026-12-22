"""
Plan comptable et journaux par défaut — sous-ensemble SIMPLIFIÉ du SYSCOHADA révisé, destiné aux TPE/PME.

Ce n'est pas le plan complet : il contient les comptes les plus utilisés et ceux qu'utilisent les
automatismes (BillFX). Chaque organisation peut ajouter ses propres comptes. Le paramétrage doit être
validé par l'expert-comptable du client (voir docs/modules/countfx.md).
"""

from decimal import Decimal

# Comptes utilisés par les automatismes : ne jamais renommer ces constantes sans migration de données.
CUSTOMERS = "411"
SUPPLIERS = "401"
VAT_COLLECTED = "4431"
VAT_DEDUCTIBLE = "4452"
BANK = "521"
MOBILE_MONEY = "552"
CASH = "571"
DEFAULT_SALES = "706"

DEFAULT_ACCOUNTS: list[tuple[str, str]] = [
    ("101", "Capital social"),
    ("121", "Report à nouveau créditeur"),
    ("162", "Emprunts auprès des établissements de crédit"),
    ("244", "Matériel et mobilier"),
    ("245", "Matériel de transport"),
    (SUPPLIERS, "Fournisseurs"),
    (CUSTOMERS, "Clients"),
    ("422", "Personnel, rémunérations dues"),
    ("431", "Sécurité sociale"),
    (VAT_COLLECTED, "TVA facturée sur ventes"),
    (VAT_DEDUCTIBLE, "TVA récupérable sur achats"),
    ("447", "État, impôts retenus à la source"),
    (BANK, "Banques locales"),
    (MOBILE_MONEY, "Monnaie électronique — téléphone portable (Mobile Money)"),
    (CASH, "Caisse"),
    ("585", "Virements de fonds"),
    ("601", "Achats de marchandises"),
    ("605", "Autres achats (eau, électricité, fournitures)"),
    ("618", "Autres frais de transport"),
    ("622", "Locations et charges locatives"),
    ("624", "Entretien, réparations et maintenance"),
    ("625", "Primes d'assurance"),
    ("627", "Publicité, publications, relations publiques"),
    ("628", "Frais de télécommunications"),
    ("631", "Frais bancaires"),
    ("632", "Rémunérations d'intermédiaires et de conseils"),
    ("641", "Impôts et taxes directs"),
    ("661", "Rémunérations directes versées au personnel"),
    ("664", "Charges sociales"),
    ("701", "Ventes de marchandises"),
    (DEFAULT_SALES, "Services vendus"),
    ("707", "Produits accessoires"),
]

SALES_JOURNAL, PURCHASES_JOURNAL, BANK_JOURNAL, CASH_JOURNAL, MOBILE_JOURNAL, GENERAL_JOURNAL = (
    "VT", "AC", "BQ", "CA", "MM", "OD")

DEFAULT_JOURNALS: list[tuple[str, str, str, str | None]] = [
    # code, nom, type, compte de trésorerie
    (SALES_JOURNAL, "Ventes", "sales", None),
    (PURCHASES_JOURNAL, "Achats", "purchases", None),
    (BANK_JOURNAL, "Banque", "treasury", BANK),
    (CASH_JOURNAL, "Caisse", "treasury", CASH),
    (MOBILE_JOURNAL, "Mobile Money", "treasury", MOBILE_MONEY),
    (GENERAL_JOURNAL, "Opérations diverses", "general", None),
]

# Moyen de paiement (BillFX / dépenses) -> journal de trésorerie
PAYMENT_JOURNALS = {
    "cash": CASH_JOURNAL,
    "mobile_money": MOBILE_JOURNAL,
    "bank_transfer": BANK_JOURNAL,
    "card": BANK_JOURNAL,
    "cheque": BANK_JOURNAL,
    "other": BANK_JOURNAL,
}

ZERO = Decimal("0")
