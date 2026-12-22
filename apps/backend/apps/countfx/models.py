"""
CountFX — Comptabilité en partie double, inspirée du SYSCOHADA révisé (zone OHADA).

Règles structurantes (voir ADR-009) :
- toute écriture est ÉQUILIBRÉE (total débit = total crédit), sur au moins deux lignes ;
- une écriture VALIDÉE est immuable : on ne la modifie ni ne la supprime, on la contre-passe
  (extourne) par une écriture inverse ;
- numérotation séquentielle SANS TROU par journal et par année, attribuée à la validation ;
- une date de CLÔTURE interdit toute écriture (création, validation, extourne) sur la période close ;
- les écritures issues de BillFX sont générées à partir des événements (jamais de lecture des
  tables BillFX) et ne se corrigent que dans BillFX (avoir, annulation de paiement).
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator, RegexValidator
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel, UUIDModel

account_code_validator = RegexValidator(r"^[1-9][0-9]{1,9}$", "Numéro de compte : 2 à 10 chiffres, sans zéro initial.")
journal_code_validator = RegexValidator(r"^[A-Z]{2,5}$", "Code journal : 2 à 5 lettres majuscules.")


class Account(UUIDModel):
    """Compte du plan comptable. La classe (1 à 9) est le premier chiffre du numéro."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="countfx_accounts")
    code = models.CharField(max_length=10, validators=[account_code_validator])
    name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    is_system = models.BooleanField(default=False)  # compte du plan par défaut (utilisé par les automatismes)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "countfx_accounts"
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_countfx_account_code")]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"

    @property
    def account_class(self) -> int:
        return int(self.code[0])


class Journal(UUIDModel):
    class Kind(models.TextChoices):
        SALES = "sales"
        PURCHASES = "purchases"
        TREASURY = "treasury"
        GENERAL = "general"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="countfx_journals")
    code = models.CharField(max_length=5, validators=[journal_code_validator])
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=20, choices=Kind.choices)
    # Journal de trésorerie : compte de banque / caisse / monnaie électronique associé.
    treasury_account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    is_system = models.BooleanField(default=False)

    class Meta:
        db_table = "countfx_journals"
        ordering = ["code"]
        constraints = [models.UniqueConstraint(fields=["organization", "code"], name="uniq_countfx_journal_code")]

    def __str__(self) -> str:
        return f"{self.code} {self.name}"


class CountFXSettings(TimeStampedModel):
    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE,
                                        related_name="countfx_settings")
    # Aucune écriture n'est possible à cette date ou avant (période clôturée).
    lock_date = models.DateField(null=True, blank=True)
    fiscal_year_start_month = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1),
                                                                                      MaxValueValidator(12)])
    # Compte de produits crédité par les factures BillFX (par défaut 706 Services vendus).
    sales_account = models.ForeignKey(Account, null=True, blank=True, on_delete=models.PROTECT, related_name="+")

    class Meta:
        db_table = "countfx_settings"


class EntrySequence(UUIDModel):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    journal = models.ForeignKey(Journal, on_delete=models.CASCADE, related_name="+")
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "countfx_sequences"
        constraints = [models.UniqueConstraint(fields=["journal", "year"], name="uniq_countfx_sequence")]


class Entry(TimeStampedModel):
    """Écriture comptable (pièce). Brouillon modifiable, puis validée et immuable."""

    class Status(models.TextChoices):
        DRAFT = "draft"
        POSTED = "posted"

    class Source(models.TextChoices):
        MANUAL = "manual"
        EXPENSE = "expense"
        BILLFX = "billfx"
        REVERSAL = "reversal"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="countfx_entries")
    journal = models.ForeignKey(Journal, on_delete=models.PROTECT, related_name="entries")
    number = models.CharField(max_length=30, blank=True)
    date = models.DateField()
    label = models.CharField(max_length=200)
    reference = models.CharField(max_length=100, blank=True)  # n° de pièce justificative (facture, reçu…)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.DRAFT, db_index=True)
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    # Clé d'idempotence des automatismes, ex. ("billfx.invoice", <id facture>).
    source_type = models.CharField(max_length=40, blank=True)
    source_reference = models.UUIDField(null=True, blank=True)
    reversal_of = models.OneToOneField("self", null=True, blank=True, on_delete=models.PROTECT,
                                       related_name="reversed_by")
    total = models.DecimalField(max_digits=16, decimal_places=2, default=0)  # total des débits
    posted_at = models.DateTimeField(null=True, blank=True)
    posted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                   related_name="+")

    class Meta:
        db_table = "countfx_entries"
        ordering = ["-date", "-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "journal", "number"], condition=~Q(number=""),
                                    name="uniq_countfx_entry_number"),
            models.UniqueConstraint(fields=["organization", "source_type", "source_reference"],
                                    condition=Q(source_reference__isnull=False) & ~Q(source_type=""),
                                    name="uniq_countfx_entry_source"),
        ]
        indexes = [
            models.Index(fields=["organization", "status", "date"]),
            models.Index(fields=["organization", "journal", "date"]),
        ]

    def __str__(self) -> str:
        return self.number or f"Brouillon {self.label}"


class EntryLine(UUIDModel):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    entry = models.ForeignKey(Entry, on_delete=models.CASCADE, related_name="lines")
    position = models.PositiveSmallIntegerField(default=0)
    account = models.ForeignKey(Account, on_delete=models.PROTECT, related_name="lines")
    label = models.CharField(max_length=200, blank=True)
    debit = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    credit = models.DecimalField(max_digits=16, decimal_places=2, default=0)

    class Meta:
        db_table = "countfx_entry_lines"
        ordering = ["position"]
        indexes = [models.Index(fields=["organization", "account"])]
        constraints = [
            # Défense en profondeur (en plus des services) : montants positifs, un seul côté renseigné.
            models.CheckConstraint(condition=Q(debit__gte=0) & Q(credit__gte=0), name="countfx_line_positive"),
            models.CheckConstraint(condition=(Q(debit=0) & Q(credit__gt=0)) | (Q(credit=0) & Q(debit__gt=0)),
                                   name="countfx_line_one_side"),
        ]


class UnpostedEvent(UUIDModel):
    """Opération BillFX qui n'a pas pu être comptabilisée automatiquement (à saisir à la main)."""

    class Reason(models.TextChoices):
        FOREIGN_CURRENCY = "foreign_currency"
        INCOMPLETE_PAYLOAD = "incomplete_payload"
        ORIGINAL_MISSING = "original_missing"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    event_type = models.CharField(max_length=100)
    source_reference = models.UUIDField()
    reason = models.CharField(max_length=30, choices=Reason.choices)
    payload = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="+")

    class Meta:
        db_table = "countfx_unposted_events"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["organization", "event_type", "source_reference"],
                                               name="uniq_countfx_unposted")]
