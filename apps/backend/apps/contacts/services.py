"""Services du répertoire de contacts."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.audit.services import record
from apps.events.publisher import publish
from apps.organizations.services import resolve_assignee
from common.exceptions import ConflictError, DomainError, NotFoundError

from .models import Contact

MAX_SEARCH_LENGTH = 100


def get_contact(organization, contact_id, *, include_archived: bool = False) -> Contact:
    """Point d'accès unique à un contact : toujours filtré par organisation."""
    qs = Contact.objects.filter(organization=organization, id=contact_id)
    if not include_archived:
        qs = qs.filter(is_archived=False)
    contact = qs.first()
    if contact is None:
        raise NotFoundError("Contact introuvable.", code="contact_not_found")
    return contact


def search(organization, *, q: str = "", archived: bool = False):
    qs = Contact.objects.filter(organization=organization, is_archived=archived).select_related("owner")
    q = (q or "").strip()[:MAX_SEARCH_LENGTH]
    if q:
        qs = qs.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(company_name__icontains=q)
                       | Q(email__icontains=q) | Q(phone__icontains=q) | Q(whatsapp__icontains=q))
    return qs


def _find_duplicate(organization, data: dict, exclude_id=None) -> Contact | None:
    conditions = Q()
    if data.get("email"):
        conditions |= Q(email__iexact=data["email"])
    for field in ("phone", "whatsapp"):
        if data.get(field):
            conditions |= Q(phone=data[field]) | Q(whatsapp=data[field])
    if not conditions:
        return None
    qs = Contact.objects.filter(organization=organization, is_archived=False).filter(conditions)
    if exclude_id:
        qs = qs.exclude(id=exclude_id)
    return qs.first()


def _apply_consent(contact: Contact, data: dict) -> None:
    if "marketing_consent" in data and data["marketing_consent"] != contact.marketing_consent:
        contact.marketing_consent_at = timezone.now() if data["marketing_consent"] else None


@transaction.atomic
def create_contact(membership, data: dict, *, allow_duplicate: bool = False, request=None) -> Contact:
    org = membership.organization
    data = dict(data)
    if not any(data.get(f) for f in ("first_name", "last_name", "company_name", "email", "phone", "whatsapp")):
        raise DomainError("Renseignez au moins un nom, un email ou un téléphone.", code="contact_empty")
    if not allow_duplicate:
        duplicate = _find_duplicate(org, data)
        if duplicate:
            raise ConflictError("Un contact avec ces coordonnées existe déjà.", code="contact_duplicate",
                                details={"existing_id": str(duplicate.id), "name": duplicate.display_name})
    owner_id = data.pop("owner_id", None)
    contact = Contact(organization=org, created_by=membership.user, **data)
    contact.owner = resolve_assignee(org, owner_id) if owner_id else membership.user
    if contact.marketing_consent:
        contact.marketing_consent_at = timezone.now()
    contact.full_clean()
    contact.save()
    publish("contact.created", {"contact_id": str(contact.id), "source": contact.source}, organization_id=org.id)
    return contact


@transaction.atomic
def update_contact(membership, contact: Contact, data: dict) -> Contact:
    data = dict(data)
    if "owner_id" in data:
        owner_id = data.pop("owner_id")
        contact.owner = resolve_assignee(contact.organization, owner_id) if owner_id else None
    _apply_consent(contact, data)
    for field, value in data.items():
        setattr(contact, field, value)
    contact.full_clean()
    contact.save()
    publish("contact.updated", {"contact_id": str(contact.id)}, organization_id=contact.organization_id)
    return contact


@transaction.atomic
def archive_contact(membership, contact: Contact, request=None) -> None:
    """Archivage (réversible) : les opportunités et conversations liées restent consultables."""
    contact.is_archived = True
    contact.save(update_fields=["is_archived", "updated_at"])
    record("contact.archived", actor=membership.user, organization=contact.organization, resource_type="contact",
           resource_id=contact.id, metadata={"name": contact.display_name}, request=request)
