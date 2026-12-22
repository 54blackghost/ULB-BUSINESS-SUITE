"""
Services BillFX — toutes les règles métier de la facturation.

Visibilité (appliquée à CHAQUE lecture/écriture) :
- `billfx.view_all` : tous les documents de l'organisation ;
- sinon : uniquement les documents dont on est responsable (owner).
Un document invisible renvoie 404, comme une ressource d'une autre organisation.

Cycle de vie :
    Devis   : draft -> sent -> accepted | declined        (accepted/sent -> conversion en facture brouillon)
    Facture : draft -> issued -> partially_paid -> paid   (issued sans paiement -> cancelled + avoir)
    Avoir   : créé directement à l'état issued par l'annulation d'une facture

Intégrité :
- contact, article et responsable sont TOUJOURS revérifiés dans l'organisation courante ;
- seuls les brouillons sont modifiables ; une facture émise est immuable ;
- numérotation des factures/avoirs attribuée à l'émission, sous verrou, dans la même transaction
  que l'émission : un rollback annule aussi l'incrément, il ne peut donc pas y avoir de trou ;
- paiements et annulations verrouillent la facture (SELECT FOR UPDATE) : deux encaissements
  simultanés ne peuvent pas dépasser le solde.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import IntegrityError, transaction
from django.db.models import F, Q, Sum
from django.utils import timezone

from apps.access.permissions import has_perm
from apps.audit.services import record
from apps.contacts.services import get_contact
from apps.events.publisher import publish
from apps.notifications.services import notify
from apps.organizations.models import Organization
from apps.organizations.services import resolve_assignee
from apps.subscriptions.services import get_module_limit
from common.exceptions import ConflictError, DomainError, ForbiddenError, NotFoundError

from . import money
from .models import BillingSettings, Document, DocumentLine, DocumentSequence, Payment, Product

MODULE = "billfx"
MAX_LINES = 100
OPEN_INVOICE_STATUSES = (Document.Status.ISSUED, Document.Status.PARTIALLY_PAID)


def today_for(organization):
    """Date du jour dans le fuseau de l'organisation (une facture d'Abidjan est datée à Abidjan)."""
    return timezone.localdate(timezone=ZoneInfo(organization.timezone))


# --------------------------------------------------------------------------- #
# Paramètres
# --------------------------------------------------------------------------- #
def get_settings(organization) -> BillingSettings:
    settings_obj, _ = BillingSettings.objects.get_or_create(organization=organization)
    return settings_obj


@transaction.atomic
def update_settings(membership, data: dict, request=None) -> BillingSettings:
    settings_obj = get_settings(membership.organization)
    for field, value in data.items():
        setattr(settings_obj, field, value)
    settings_obj.full_clean()
    settings_obj.save()
    record("billfx.settings_updated", actor=membership.user, organization=membership.organization,
           resource_type="billfx_settings", resource_id=settings_obj.id, metadata={"fields": sorted(data)},
           request=request)
    return settings_obj


# --------------------------------------------------------------------------- #
# Catalogue
# --------------------------------------------------------------------------- #
def search_products(organization, *, q: str = "", archived: bool = False):
    qs = Product.objects.filter(organization=organization, is_archived=archived)
    q = (q or "").strip()[:100]
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(description__icontains=q))
    return qs


def get_product(organization, product_id, *, include_archived: bool = True) -> Product:
    qs = Product.objects.filter(organization=organization, id=product_id)
    if not include_archived:
        qs = qs.filter(is_archived=False)
    product = qs.first()
    if product is None:
        raise NotFoundError("Article introuvable.", code="product_not_found")
    return product


def create_product(membership, data: dict) -> Product:
    product = Product(organization=membership.organization, **data)
    product.full_clean()
    product.save()
    return product


def update_product(product: Product, data: dict) -> Product:
    for field, value in data.items():
        setattr(product, field, value)
    product.full_clean()
    product.save()
    return product


# --------------------------------------------------------------------------- #
# Documents : visibilité
# --------------------------------------------------------------------------- #
def visible_documents(membership):
    qs = Document.objects.filter(organization=membership.organization).select_related("contact", "owner",
                                                                                    "organization")
    if not has_perm(membership, "billfx.view_all"):
        qs = qs.filter(owner=membership.user)
    return qs


def get_document(membership, document_id, *, lock: bool = False) -> Document:
    qs = visible_documents(membership).filter(id=document_id)
    if lock:
        # Verrou sur la ligne du document uniquement (pas sur les tables jointes).
        qs = qs.select_for_update(of=("self",))
    document = qs.first()
    if document is None:
        raise NotFoundError("Document introuvable.", code="document_not_found")
    return document


def _resolve_owner(membership, owner_id):
    """Sans `view_all`, on ne peut attribuer un document qu'à soi-même."""
    if owner_id is None or str(owner_id) == str(membership.user.id):
        return membership.user
    if not has_perm(membership, "billfx.view_all"):
        raise ForbiddenError("Vous ne pouvez attribuer un document qu'à vous-même.", code="assign_forbidden")
    return resolve_assignee(membership.organization, owner_id, permission="billfx.view")


# --------------------------------------------------------------------------- #
# Documents : instantanés, numérotation, lignes
# --------------------------------------------------------------------------- #
def customer_snapshot(contact) -> dict:
    return {"name": contact.display_name, "company_name": contact.company_name, "email": contact.email,
            "phone": contact.phone, "address": contact.address, "city": contact.city,
            "country_code": contact.country_code}


def seller_snapshot(organization, settings_obj: BillingSettings) -> dict:
    return {"name": organization.legal_name or organization.name, "email": organization.email,
            "phone": organization.phone, "address": organization.address, "city": organization.city,
            "country_code": organization.country_code, "logo_url": organization.logo_url,
            "registration": settings_obj.company_registration, "tax_id": settings_obj.company_tax_id,
            "bank_details": settings_obj.bank_details, "footer": settings_obj.footer}


def _freeze(document: Document) -> None:
    """Fige les coordonnées client et vendeur au moment où le document quitte l'état brouillon."""
    document.customer_snapshot = customer_snapshot(document.contact)
    document.seller_snapshot = seller_snapshot(document.organization, get_settings(document.organization))


def _prefix(settings_obj: BillingSettings, kind: str) -> str:
    return {Document.Kind.QUOTE: settings_obj.quote_prefix, Document.Kind.INVOICE: settings_obj.invoice_prefix,
            Document.Kind.CREDIT_NOTE: settings_obj.credit_note_prefix}[kind]


def _next_number(organization, kind: str, year: int) -> str:
    """Numéro suivant, sous verrou. DOIT être appelé dans la transaction qui enregistre le document."""
    seq = DocumentSequence.objects.select_for_update().filter(organization=organization, kind=kind, year=year).first()
    if seq is None:
        try:
            with transaction.atomic():  # point de sauvegarde : une collision n'annule pas la transaction
                seq = DocumentSequence.objects.create(organization=organization, kind=kind, year=year)
        except IntegrityError:  # créée au même instant par une autre requête
            seq = DocumentSequence.objects.select_for_update().get(organization=organization, kind=kind, year=year)
    seq.last_number += 1
    seq.save(update_fields=["last_number"])
    return f"{_prefix(get_settings(organization), kind)}-{year}-{seq.last_number:05d}"


def _write_lines(document: Document, lines_data: list[dict]) -> None:
    """Remplace les lignes d'un brouillon et recalcule les totaux. Les montants viennent du serveur seul."""
    if len(lines_data) > MAX_LINES:
        raise DomainError(f"{MAX_LINES} lignes maximum.", code="too_many_lines")
    org = document.organization
    default_tax = get_settings(org).default_tax_rate
    document.lines.all().delete()
    rows, computed = [], []
    for position, data in enumerate(lines_data):
        product = None
        if data.get("product_id"):
            product = get_product(org, data["product_id"], include_archived=False)
        description = data.get("description") or (product.name if product else "")
        if not description.strip():
            raise DomainError("Chaque ligne doit avoir une désignation.", code="line_description_required",
                              details={"line": position})
        unit_price = data.get("unit_price")
        if unit_price is None:
            if product is None:
                raise DomainError("Prix unitaire manquant.", code="line_price_required", details={"line": position})
            unit_price = product.unit_price
        tax_rate = data.get("tax_rate")
        if tax_rate is None:
            tax_rate = product.tax_rate if product else default_tax
        discount = data.get("discount_percent") or Decimal("0")
        amounts = money.compute_line(quantity=data["quantity"], unit_price=unit_price, discount_percent=discount,
                                     tax_rate=tax_rate, currency=document.currency)
        computed.append(amounts)
        rows.append(DocumentLine(organization_id=org.id, document=document, position=position, product=product,
                                 description=description.strip()[:500], quantity=data["quantity"],
                                 unit=(data.get("unit") if data.get("unit") is not None else
                                       (product.unit if product else ""))[:20],
                                 unit_price=unit_price, discount_percent=discount, tax_rate=tax_rate, **amounts))
    DocumentLine.objects.bulk_create(rows)
    totals = money.compute_totals(computed)
    document.subtotal, document.tax_total, document.total = totals["subtotal"], totals["tax_total"], totals["total"]


def _copy_lines(source: Document, target: Document) -> None:
    DocumentLine.objects.bulk_create([
        DocumentLine(organization_id=target.organization_id, document=target, position=line.position,
                     product_id=line.product_id, description=line.description, quantity=line.quantity,
                     unit=line.unit, unit_price=line.unit_price, discount_percent=line.discount_percent,
                     tax_rate=line.tax_rate, subtotal=line.subtotal, tax_amount=line.tax_amount, total=line.total)
        for line in source.lines.all()
    ])
    target.subtotal, target.tax_total, target.total = source.subtotal, source.tax_total, source.total


def _event_payload(document: Document, **extra) -> dict:
    """
    Charge utile des événements BillFX. Elle se suffit à elle-même : CountFX y lit HT, TVA, TTC,
    date et client pour passer l'écriture comptable sans jamais lire les tables de BillFX (ADR-007).
    """
    customer = (document.customer_snapshot or {}).get("name") or document.contact.display_name
    return {"document_id": str(document.id), "kind": document.kind, "number": document.number,
            "contact_id": str(document.contact_id), "customer_name": customer[:200],
            "subtotal": str(document.subtotal), "tax_total": str(document.tax_total), "total": str(document.total),
            "currency": document.currency, "issue_date": str(document.issue_date) if document.issue_date else None,
            "source": document.source,
            "source_reference": str(document.source_reference) if document.source_reference else None, **extra}


def _audit(membership, action: str, document: Document, request=None, **metadata) -> None:
    record(action, actor=membership.user if membership else None, organization=document.organization,
           resource_type=f"billfx_{document.kind}", resource_id=document.id,
           metadata={"number": document.number, "total": str(document.total), "currency": document.currency,
                     **metadata}, request=request)


# --------------------------------------------------------------------------- #
# Documents : création et modification (brouillons)
# --------------------------------------------------------------------------- #
def _new_document(organization, *, kind: str, contact, currency: str, owner, created_by, source=Document.Source.MANUAL,
                  source_reference=None, related_document=None, notes=None, terms=None) -> Document:
    settings_obj = get_settings(organization)
    document = Document(organization=organization, kind=kind, contact=contact, currency=currency, owner=owner,
                        created_by=created_by, source=source, source_reference=source_reference,
                        related_document=related_document,
                        notes=settings_obj.default_notes if notes is None else notes,
                        terms=settings_obj.default_terms if terms is None else terms)
    if kind == Document.Kind.QUOTE:
        # Les devis sont numérotés dès leur création (la loi n'impose pas de séquence sans trou aux devis).
        today = today_for(organization)
        document.number = _next_number(organization, kind, today.year)
        document.issue_date = today
        document.valid_until = today + timedelta(days=settings_obj.quote_validity_days)
    return document


@transaction.atomic
def create_document(membership, data: dict, request=None) -> Document:
    org = membership.organization
    kind = data["kind"]
    contact = get_contact(org, data["contact_id"])
    owner = _resolve_owner(membership, data.get("owner_id"))
    document = _new_document(org, kind=kind, contact=contact, currency=data.get("currency") or org.default_currency,
                             owner=owner, created_by=membership.user, source_reference=data.get("source_reference"),
                             source=Document.Source.RELANCEFX if data.get("source_reference") else
                             Document.Source.MANUAL, notes=data.get("notes"), terms=data.get("terms"))
    for field in ("due_date", "valid_until"):
        if data.get(field):
            setattr(document, field, data[field])
    if kind == Document.Kind.QUOTE and data.get("issue_date"):
        document.issue_date = data["issue_date"]
    _check_dates(document)
    document.full_clean(exclude=["contact", "owner", "created_by", "related_document"])
    document.save()
    _write_lines(document, data["lines"])
    document.save(update_fields=["subtotal", "tax_total", "total", "updated_at"])
    publish(f"{kind}.created", _event_payload(document), organization_id=org.id)
    return document


def _check_dates(document: Document) -> None:
    if document.valid_until and document.issue_date and document.valid_until < document.issue_date:
        raise DomainError("La date de validité précède la date du devis.", code="invalid_dates")
    if document.due_date and document.issue_date and document.due_date < document.issue_date:
        raise DomainError("L'échéance précède la date d'émission.", code="invalid_dates")


def _assert_draft(document: Document) -> None:
    if not document.is_editable:
        raise ConflictError("Seul un brouillon peut être modifié. Dupliquez le document ou annulez la facture.",
                            code="document_locked")


@transaction.atomic
def update_document(membership, document: Document, data: dict) -> Document:
    _assert_draft(document)
    data = dict(data)
    if "contact_id" in data:
        document.contact = get_contact(document.organization, data.pop("contact_id"))
    if "owner_id" in data:
        document.owner = _resolve_owner(membership, data.pop("owner_id"))
    lines = data.pop("lines", None)
    if "issue_date" in data and document.kind != Document.Kind.QUOTE:
        data.pop("issue_date")  # la date d'une facture est celle de son émission, fixée par le serveur
    for field, value in data.items():
        setattr(document, field, value)
    _check_dates(document)
    if lines is not None or "currency" in data:
        # Changer de devise impose de recalculer les arrondis : on réécrit les lignes.
        _write_lines(document, lines if lines is not None else _lines_as_input(document))
    document.full_clean(exclude=["contact", "owner", "created_by", "related_document"])
    document.save()
    return document


def _lines_as_input(document: Document) -> list[dict]:
    return [{"product_id": None, "description": line.description, "quantity": line.quantity, "unit": line.unit,
             "unit_price": line.unit_price, "discount_percent": line.discount_percent, "tax_rate": line.tax_rate}
            for line in document.lines.all()]


@transaction.atomic
def delete_document(membership, document: Document, request=None) -> None:
    _assert_draft(document)
    _audit(membership, "billfx.draft_deleted", document, request)
    document.delete()


@transaction.atomic
def duplicate_document(membership, document: Document) -> Document:
    if document.kind == Document.Kind.CREDIT_NOTE:
        raise DomainError("Un avoir ne peut pas être dupliqué.", code="document_not_duplicable")
    org = membership.organization
    contact = get_contact(org, document.contact_id)  # contact archivé => refus explicite
    copy = _new_document(org, kind=document.kind, contact=contact, currency=document.currency, owner=membership.user,
                         created_by=membership.user, notes=document.notes, terms=document.terms)
    copy.save()
    _copy_lines(document, copy)
    copy.save(update_fields=["subtotal", "tax_total", "total", "updated_at"])
    return copy


# --------------------------------------------------------------------------- #
# Devis
# --------------------------------------------------------------------------- #
def _assert_kind(document: Document, kind: str) -> None:
    if document.kind != kind:
        raise DomainError("Action impossible pour ce type de document.", code="invalid_document_kind")


def _assert_has_lines(document: Document) -> None:
    if not document.lines.exists():
        raise DomainError("Le document ne contient aucune ligne.", code="document_empty")


@transaction.atomic
def send_quote(membership, quote: Document) -> Document:
    _assert_kind(quote, Document.Kind.QUOTE)
    if quote.status != Document.Status.DRAFT:
        raise ConflictError("Ce devis a déjà été envoyé.", code="invalid_status")
    _assert_has_lines(quote)
    _freeze(quote)
    quote.status = Document.Status.SENT
    quote.sent_at = timezone.now()
    quote.save()
    publish("quote.sent", _event_payload(quote), organization_id=quote.organization_id)
    return quote


def _mark_accepted(quote: Document) -> None:
    if not quote.customer_snapshot:
        _freeze(quote)
    quote.status = Document.Status.ACCEPTED
    quote.accepted_at = timezone.now()
    quote.save()
    publish("quote.accepted", _event_payload(quote), organization_id=quote.organization_id)


@transaction.atomic
def accept_quote(membership, quote: Document) -> Document:
    _assert_kind(quote, Document.Kind.QUOTE)
    if quote.status not in (Document.Status.DRAFT, Document.Status.SENT):
        raise ConflictError("Ce devis ne peut plus être accepté.", code="invalid_status")
    _assert_has_lines(quote)
    _mark_accepted(quote)
    return quote


@transaction.atomic
def decline_quote(membership, quote: Document) -> Document:
    _assert_kind(quote, Document.Kind.QUOTE)
    if quote.status not in (Document.Status.DRAFT, Document.Status.SENT):
        raise ConflictError("Ce devis ne peut plus être refusé.", code="invalid_status")
    quote.status = Document.Status.DECLINED
    quote.declined_at = timezone.now()
    quote.save()
    publish("quote.declined", _event_payload(quote), organization_id=quote.organization_id)
    return quote


@transaction.atomic
def convert_quote(membership, quote: Document) -> Document:
    """Crée la facture BROUILLON correspondant au devis (le devis passe « accepté »)."""
    _assert_kind(quote, Document.Kind.QUOTE)
    if quote.status not in (Document.Status.DRAFT, Document.Status.SENT, Document.Status.ACCEPTED):
        raise ConflictError("Un devis refusé ne peut pas être facturé.", code="invalid_status")
    if quote.derived_documents.filter(kind=Document.Kind.INVOICE).exists():
        raise ConflictError("Ce devis a déjà été converti en facture.", code="quote_already_converted")
    _assert_has_lines(quote)
    if quote.status != Document.Status.ACCEPTED:
        _mark_accepted(quote)
    org = quote.organization
    invoice = _new_document(org, kind=Document.Kind.INVOICE, contact=get_contact(org, quote.contact_id),
                            currency=quote.currency, owner=quote.owner or membership.user, created_by=membership.user,
                            source=quote.source, source_reference=quote.source_reference, related_document=quote,
                            notes=quote.notes, terms=quote.terms)
    invoice.save()
    _copy_lines(quote, invoice)
    invoice.save(update_fields=["subtotal", "tax_total", "total", "updated_at"])
    publish("invoice.drafted", _event_payload(invoice, quote_id=str(quote.id)), organization_id=org.id)
    return invoice


# --------------------------------------------------------------------------- #
# Factures
# --------------------------------------------------------------------------- #
@transaction.atomic
def issue_invoice(membership, invoice: Document, request=None) -> Document:
    _assert_kind(invoice, Document.Kind.INVOICE)
    if invoice.status != Document.Status.DRAFT:
        raise ConflictError("Cette facture est déjà émise.", code="invalid_status")
    _assert_has_lines(invoice)
    if invoice.total <= 0:
        raise DomainError("Le montant d'une facture doit être positif.", code="invoice_amount_invalid")

    org = invoice.organization
    Organization.objects.select_for_update().get(pk=org.pk)  # quota exact sous concurrence
    today = today_for(org)
    limit = get_module_limit(org, MODULE, "max_invoices_per_month")
    if limit is not None:
        issued = Document.objects.filter(organization=org, kind=Document.Kind.INVOICE, issue_date__year=today.year,
                                         issue_date__month=today.month).exclude(number="").count()
        if issued >= limit:
            raise ConflictError("Quota mensuel de factures de votre offre atteint.", code="quota_reached",
                                details={"max_invoices_per_month": limit})

    invoice.number = _next_number(org, Document.Kind.INVOICE, today.year)
    invoice.issue_date = today
    if invoice.due_date is None:
        invoice.due_date = today + timedelta(days=get_settings(org).payment_terms_days)
    elif invoice.due_date < today:
        raise DomainError("L'échéance ne peut pas précéder la date d'émission.", code="invalid_dates")
    _freeze(invoice)
    invoice.status = Document.Status.ISSUED
    invoice.issued_at = timezone.now()
    invoice.save()
    _audit(membership, "billfx.invoice_issued", invoice, request)
    # Nom d'événement de la spécification : la facture existe légalement à son émission.
    publish("invoice.created", _event_payload(invoice, due_date=str(invoice.due_date)), organization_id=org.id)
    return invoice


@transaction.atomic
def cancel_invoice(membership, invoice: Document, reason: str, request=None) -> Document:
    """Annule une facture émise SANS encaissement en émettant un avoir du même montant. Renvoie l'avoir."""
    _assert_kind(invoice, Document.Kind.INVOICE)
    if invoice.status == Document.Status.DRAFT:
        raise ConflictError("Un brouillon se supprime, il ne s'annule pas.", code="invalid_status")
    if invoice.status == Document.Status.CANCELLED:
        raise ConflictError("Cette facture est déjà annulée.", code="invalid_status")
    if invoice.amount_paid > 0:
        raise ConflictError("Annulez d'abord les paiements enregistrés sur cette facture.",
                            code="invoice_has_payments")
    org = invoice.organization
    today = today_for(org)
    credit_note = Document(organization=org, kind=Document.Kind.CREDIT_NOTE, status=Document.Status.ISSUED,
                           number=_next_number(org, Document.Kind.CREDIT_NOTE, today.year), contact=invoice.contact,
                           customer_snapshot=invoice.customer_snapshot, seller_snapshot=invoice.seller_snapshot,
                           currency=invoice.currency, issue_date=today, related_document=invoice,
                           owner=invoice.owner, created_by=membership.user, source=invoice.source,
                           source_reference=invoice.source_reference, issued_at=timezone.now(),
                           notes=f"Avoir annulant la facture {invoice.number}. Motif : {reason}"[:2000])
    credit_note.save()
    _copy_lines(invoice, credit_note)
    credit_note.save(update_fields=["subtotal", "tax_total", "total", "updated_at"])

    invoice.status = Document.Status.CANCELLED
    invoice.cancelled_at = timezone.now()
    invoice.cancel_reason = reason
    invoice.save()
    _audit(membership, "billfx.invoice_cancelled", invoice, request, reason=reason, credit_note=credit_note.number)
    publish("invoice.cancelled", _event_payload(invoice, credit_note_id=str(credit_note.id), reason=reason),
            organization_id=org.id)
    publish("credit_note.issued", _event_payload(credit_note, invoice_id=str(invoice.id)), organization_id=org.id)
    return credit_note


# --------------------------------------------------------------------------- #
# Paiements
# --------------------------------------------------------------------------- #
def visible_payments(membership):
    qs = Payment.objects.filter(organization=membership.organization).select_related(
        "invoice", "invoice__contact", "recorded_by")
    if not has_perm(membership, "billfx.view_all"):
        qs = qs.filter(invoice__owner=membership.user)
    return qs


def get_payment(membership, payment_id) -> Payment:
    payment = visible_payments(membership).filter(id=payment_id).first()
    if payment is None:
        raise NotFoundError("Paiement introuvable.", code="payment_not_found")
    return payment


def _refresh_payment_status(invoice: Document) -> None:
    paid = invoice.payments.filter(voided_at__isnull=True).aggregate(s=Sum("amount"))["s"] or Decimal("0")
    invoice.amount_paid = paid
    if paid >= invoice.total:
        invoice.status = Document.Status.PAID
        invoice.paid_at = invoice.paid_at or timezone.now()
    else:
        invoice.status = Document.Status.PARTIALLY_PAID if paid > 0 else Document.Status.ISSUED
        invoice.paid_at = None
    invoice.save(update_fields=["amount_paid", "status", "paid_at", "updated_at"])


@transaction.atomic
def record_payment(membership, invoice_id, data: dict, request=None) -> Payment:
    invoice = get_document(membership, invoice_id, lock=True)
    _assert_kind(invoice, Document.Kind.INVOICE)
    if invoice.status not in OPEN_INVOICE_STATUSES:
        raise ConflictError("Cette facture n'attend aucun paiement.", code="invalid_status")
    amount = money.round_money(data["amount"], invoice.currency)
    if amount <= 0:
        raise DomainError("Le montant doit être positif.", code="payment_amount_invalid")
    if amount > invoice.balance_due:
        raise DomainError("Le montant dépasse le reste à payer.", code="payment_exceeds_balance",
                          details={"balance_due": str(invoice.balance_due)})
    if data["paid_on"] > today_for(invoice.organization):
        raise DomainError("La date de paiement ne peut pas être dans le futur.", code="payment_date_invalid")
    if invoice.issue_date and data["paid_on"] < invoice.issue_date:
        raise DomainError("La date de paiement précède la date de la facture.", code="payment_date_invalid")

    payment = Payment.objects.create(organization_id=invoice.organization_id, invoice=invoice, amount=amount,
                                     method=data["method"], paid_on=data["paid_on"],
                                     reference=data.get("reference", ""), notes=data.get("notes", ""),
                                     recorded_by=membership.user)
    was_paid = invoice.status == Document.Status.PAID
    _refresh_payment_status(invoice)
    record("billfx.payment_recorded", actor=membership.user, organization=invoice.organization,
           resource_type="billfx_payment", resource_id=payment.id,
           metadata={"invoice": invoice.number, "amount": str(amount), "currency": invoice.currency,
                     "method": payment.method}, request=request)
    # Nom d'événement de la spécification : point d'entrée de CountFX.
    publish("payment.confirmed", {"payment_id": str(payment.id), "invoice_id": str(invoice.id),
                                  "invoice_number": invoice.number, "contact_id": str(invoice.contact_id),
                                  "amount": str(amount), "currency": invoice.currency, "method": payment.method,
                                  "paid_on": str(payment.paid_on)}, organization_id=invoice.organization_id)
    if invoice.status == Document.Status.PAID and not was_paid:
        publish("invoice.paid", _event_payload(invoice), organization_id=invoice.organization_id)
        if invoice.owner_id and invoice.owner_id != membership.user.id:
            notify(invoice.owner, "Facture payée", f"La facture {invoice.number} est entièrement réglée.",
                   organization=invoice.organization, link=f"/apps/billfx/documents/{invoice.id}")
    return payment


@transaction.atomic
def void_payment(membership, payment_id, reason: str, request=None) -> Payment:
    payment = get_payment(membership, payment_id)
    invoice = get_document(membership, payment.invoice_id, lock=True)
    payment = Payment.objects.select_for_update().get(pk=payment.pk)
    if payment.voided_at:
        raise ConflictError("Ce paiement est déjà annulé.", code="payment_already_voided")
    payment.voided_at = timezone.now()
    payment.voided_by = membership.user
    payment.void_reason = reason
    payment.save(update_fields=["voided_at", "voided_by", "void_reason"])
    _refresh_payment_status(invoice)
    record("billfx.payment_voided", actor=membership.user, organization=invoice.organization,
           resource_type="billfx_payment", resource_id=payment.id,
           metadata={"invoice": invoice.number, "amount": str(payment.amount), "reason": reason}, request=request)
    publish("payment.voided", {"payment_id": str(payment.id), "invoice_id": str(invoice.id),
                               "amount": str(payment.amount), "currency": invoice.currency, "reason": reason},
            organization_id=invoice.organization_id)
    return payment


# --------------------------------------------------------------------------- #
# Interconnexion : opportunité gagnée dans RelanceFX -> devis brouillon
# --------------------------------------------------------------------------- #
@transaction.atomic
def draft_quote_from_lead(organization, payload: dict) -> Document | None:
    """
    Appelé par le handler de `lead.converted`. Idempotent (une seule fois par opportunité).
    Toutes les références du payload sont revérifiées dans l'organisation de l'événement.
    """
    from apps.contacts.models import Contact
    from apps.organizations.models import Membership

    lead_id = payload.get("lead_id")
    if not lead_id or Document.objects.filter(organization=organization, source_reference=lead_id).exists():
        return None
    contact = Contact.objects.filter(organization=organization, id=payload.get("contact_id"),
                                     is_archived=False).first()
    if contact is None:
        return None
    owner = None
    if payload.get("owner_id"):
        membership = (Membership.objects.select_related("user", "role")
                      .filter(organization=organization, user_id=payload["owner_id"],
                              status=Membership.Status.ACTIVE).first())
        if membership and has_perm(membership, "billfx.view"):
            owner = membership.user

    currency = payload.get("currency") or organization.default_currency
    quote = _new_document(organization, kind=Document.Kind.QUOTE, contact=contact, currency=currency, owner=owner,
                          created_by=None, source=Document.Source.RELANCEFX, source_reference=lead_id)
    quote.full_clean(exclude=["contact", "owner", "created_by", "related_document"])
    quote.save()
    try:
        value = Decimal(str(payload.get("value") or "0"))
    except ArithmeticError:
        value = Decimal("0")
    _write_lines(quote, [{"description": (payload.get("title") or "Prestation")[:500], "quantity": Decimal("1"),
                          "unit_price": max(value, Decimal("0"))}])
    quote.save(update_fields=["subtotal", "tax_total", "total", "updated_at"])
    publish("quote.created", _event_payload(quote), organization_id=organization.id)
    if owner:
        notify(owner, "Devis prêt à envoyer",
               f"Un devis brouillon {quote.number} a été préparé pour l'opportunité gagnée.",
               organization=organization, link=f"/apps/billfx/documents/{quote.id}")
    return quote


# --------------------------------------------------------------------------- #
# Statistiques
# --------------------------------------------------------------------------- #
def stats(membership) -> dict:
    org = membership.organization
    docs = visible_documents(membership)
    currency = org.default_currency
    today = today_for(org)
    month_start = today.replace(day=1)
    balance = Sum(F("total") - F("amount_paid"))

    open_invoices = docs.filter(kind=Document.Kind.INVOICE, status__in=OPEN_INVOICE_STATUSES, currency=currency)
    overdue = open_invoices.filter(due_date__lt=today)
    invoiced = docs.filter(kind=Document.Kind.INVOICE, issue_date__gte=month_start, currency=currency).exclude(
        status__in=[Document.Status.DRAFT, Document.Status.CANCELLED])
    pending_quotes = docs.filter(kind=Document.Kind.QUOTE, status=Document.Status.SENT, currency=currency)
    collected = visible_payments(membership).filter(voided_at__isnull=True, paid_on__gte=month_start,
                                                    invoice__currency=currency)
    return {
        "currency": currency,
        "outstanding": {"count": open_invoices.count(), "amount": _amount(open_invoices.aggregate(v=balance)["v"])},
        "overdue": {"count": overdue.count(), "amount": _amount(overdue.aggregate(v=balance)["v"])},
        "invoiced_this_month": {"count": invoiced.count(), "amount": _amount(invoiced.aggregate(v=Sum("total"))["v"])},
        "collected_this_month": _amount(collected.aggregate(v=Sum("amount"))["v"]),
        "pending_quotes": {"count": pending_quotes.count(),
                           "amount": _amount(pending_quotes.aggregate(v=Sum("total"))["v"])},
        "drafts": docs.filter(status=Document.Status.DRAFT).count(),
    }


def _amount(value) -> str:
    """Format monétaire stable quel que soit le moteur SQL (SQLite perd l'échelle sur les expressions)."""
    return str(Decimal(value or 0).quantize(Decimal("0.01")))
