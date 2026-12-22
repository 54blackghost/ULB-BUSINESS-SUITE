"""
BillFX — Facturation : devis, factures, avoirs, paiements, catalogue d'articles.

Règles structurantes (voir ADR-008) :
- une facture ÉMISE est immuable : elle ne se modifie ni ne se supprime ; on l'annule par un AVOIR ;
- la numérotation des factures et avoirs est séquentielle et SANS TROU, par organisation et par année ;
- les montants sont TOUJOURS calculés par le serveur (jamais acceptés du client) ;
- à l'émission, les coordonnées du client et du vendeur sont figées (`*_snapshot`) : modifier le
  contact ou l'organisation ensuite ne réécrit pas une facture déjà envoyée.

Ces données appartiennent à NOS clients (factures de leurs propres clients) et n'ont rien à voir
avec les factures d'abonnement émises par ULB (`subscriptions.Invoice`).
"""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from common.models import TimeStampedModel, UUIDModel
from common.validators import validate_currency_code

_PERCENT = [MinValueValidator(0), MaxValueValidator(100)]


class BillingSettings(TimeStampedModel):
    """Paramètres de facturation d'une organisation (un enregistrement par organisation)."""

    organization = models.OneToOneField("organizations.Organization", on_delete=models.CASCADE,
                                        related_name="billfx_settings")
    quote_prefix = models.CharField(max_length=10, default="DEV")
    invoice_prefix = models.CharField(max_length=10, default="FAC")
    credit_note_prefix = models.CharField(max_length=10, default="AV")
    default_tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=18, validators=_PERCENT)
    payment_terms_days = models.PositiveSmallIntegerField(default=30, validators=[MaxValueValidator(365)])
    quote_validity_days = models.PositiveSmallIntegerField(default=30, validators=[MaxValueValidator(365)])
    # Mentions légales du vendeur, reprises sur chaque document (RCCM, NCC/IFU/NIF, banque…)
    company_registration = models.CharField(max_length=100, blank=True)
    company_tax_id = models.CharField(max_length=100, blank=True)
    bank_details = models.TextField(max_length=1000, blank=True)
    default_notes = models.TextField(max_length=2000, blank=True)
    default_terms = models.TextField(max_length=2000, blank=True)
    footer = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "billfx_settings"


class DocumentSequence(UUIDModel):
    """Dernier numéro attribué par (organisation, type, année). Verrouillé (SELECT FOR UPDATE) à chaque émission."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    kind = models.CharField(max_length=20)
    year = models.PositiveSmallIntegerField()
    last_number = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "billfx_sequences"
        constraints = [models.UniqueConstraint(fields=["organization", "kind", "year"], name="uniq_billfx_sequence")]


class Product(TimeStampedModel):
    """Article ou prestation du catalogue (sert à pré-remplir les lignes ; la ligne garde sa propre copie)."""

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="billfx_products")
    name = models.CharField(max_length=200)
    description = models.TextField(max_length=1000, blank=True)
    unit = models.CharField(max_length=20, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2, validators=[MinValueValidator(0)])
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=_PERCENT)
    is_archived = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "billfx_products"
        ordering = ["name"]
        indexes = [models.Index(fields=["organization", "is_archived", "name"])]

    def __str__(self) -> str:
        return self.name


class Document(TimeStampedModel):
    """Devis, facture ou avoir."""

    class Kind(models.TextChoices):
        QUOTE = "quote"
        INVOICE = "invoice"
        CREDIT_NOTE = "credit_note"

    class Status(models.TextChoices):
        DRAFT = "draft"
        # Devis
        SENT = "sent"
        ACCEPTED = "accepted"
        DECLINED = "declined"
        # Factures / avoirs
        ISSUED = "issued"
        PARTIALLY_PAID = "partially_paid"
        PAID = "paid"
        CANCELLED = "cancelled"

    class Source(models.TextChoices):
        MANUAL = "manual"
        RELANCEFX = "relancefx"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="billfx_documents")
    kind = models.CharField(max_length=20, choices=Kind.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT, db_index=True)
    # Vide tant qu'un brouillon de facture n'est pas émis (numérotation sans trou).
    number = models.CharField(max_length=30, blank=True)
    contact = models.ForeignKey("contacts.Contact", on_delete=models.PROTECT, related_name="billfx_documents")
    customer_snapshot = models.JSONField(default=dict, blank=True)
    seller_snapshot = models.JSONField(default=dict, blank=True)
    currency = models.CharField(max_length=3, validators=[validate_currency_code])
    issue_date = models.DateField(null=True, blank=True)
    due_date = models.DateField(null=True, blank=True)      # factures
    valid_until = models.DateField(null=True, blank=True)   # devis
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    tax_total = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    amount_paid = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    notes = models.TextField(max_length=2000, blank=True)   # visibles par le client
    terms = models.TextField(max_length=2000, blank=True)   # conditions de paiement / de vente
    source = models.CharField(max_length=20, choices=Source.choices, default=Source.MANUAL)
    # Référence opaque vers l'objet d'origine dans un autre logiciel (opportunité RelanceFX).
    source_reference = models.UUIDField(null=True, blank=True, db_index=True)
    # Devis -> facture issue de sa conversion ; avoir -> facture annulée.
    related_document = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT,
                                         related_name="derived_documents")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                              related_name="+")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    sent_at = models.DateTimeField(null=True, blank=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    declined_at = models.DateTimeField(null=True, blank=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    cancel_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "billfx_documents"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["organization", "kind", "number"], condition=~Q(number=""),
                                    name="uniq_billfx_document_number"),
        ]
        indexes = [
            models.Index(fields=["organization", "kind", "status", "-created_at"]),
            models.Index(fields=["organization", "owner"]),
            models.Index(fields=["organization", "due_date"]),
        ]

    def __str__(self) -> str:
        return self.number or f"{self.get_kind_display()} brouillon"

    @property
    def balance_due(self):
        return self.total - self.amount_paid

    @property
    def is_editable(self) -> bool:
        return self.status == self.Status.DRAFT


class DocumentLine(UUIDModel):
    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE, related_name="+")
    document = models.ForeignKey(Document, on_delete=models.CASCADE, related_name="lines")
    position = models.PositiveSmallIntegerField(default=0)
    product = models.ForeignKey(Product, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    description = models.CharField(max_length=500)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit = models.CharField(max_length=20, blank=True)
    unit_price = models.DecimalField(max_digits=14, decimal_places=2)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=_PERCENT)
    tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=0, validators=_PERCENT)
    subtotal = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    tax_amount = models.DecimalField(max_digits=16, decimal_places=2, default=0)
    total = models.DecimalField(max_digits=16, decimal_places=2, default=0)

    class Meta:
        db_table = "billfx_document_lines"
        ordering = ["position"]


class Payment(UUIDModel):
    """Encaissement sur une facture. Jamais supprimé : une erreur se corrige par annulation (void) motivée."""

    class Method(models.TextChoices):
        CASH = "cash"
        MOBILE_MONEY = "mobile_money"
        BANK_TRANSFER = "bank_transfer"
        CARD = "card"
        CHEQUE = "cheque"
        OTHER = "other"

    organization = models.ForeignKey("organizations.Organization", on_delete=models.CASCADE,
                                     related_name="billfx_payments")
    invoice = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=16, decimal_places=2, validators=[MinValueValidator(0)])
    method = models.CharField(max_length=20, choices=Method.choices)
    paid_on = models.DateField()
    reference = models.CharField(max_length=100, blank=True)
    notes = models.CharField(max_length=500, blank=True)
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    voided_at = models.DateTimeField(null=True, blank=True)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
                                  related_name="+")
    void_reason = models.CharField(max_length=300, blank=True)

    class Meta:
        db_table = "billfx_payments"
        ordering = ["-paid_on", "-created_at"]
        indexes = [models.Index(fields=["organization", "paid_on"])]
