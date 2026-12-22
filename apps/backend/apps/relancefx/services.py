"""
Services RelanceFX.

Visibilité (appliquée à CHAQUE lecture/écriture) :
- `relancefx.view_all` : toutes les opportunités de l'organisation ;
- sinon : uniquement les opportunités dont on est responsable (owner).
Une opportunité invisible renvoie 404, comme une ressource d'une autre organisation.

Intégrité multi-tenant : contact, étape et responsable sont TOUJOURS revérifiés
comme appartenant à l'organisation courante (un id d'une autre entreprise est refusé).
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, Max, Q, Sum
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

from .models import FollowUp, Lead, LeadActivity, PipelineStage

MODULE = "relancefx"
DEFAULT_STAGES = [
    ("Nouveau", PipelineStage.Kind.OPEN, 10),
    ("Contacté", PipelineStage.Kind.OPEN, 20),
    ("Qualifié", PipelineStage.Kind.OPEN, 40),
    ("Proposition", PipelineStage.Kind.OPEN, 60),
    ("Négociation", PipelineStage.Kind.OPEN, 80),
    ("Gagné", PipelineStage.Kind.WON, 100),
    ("Perdu", PipelineStage.Kind.LOST, 0),
]


# --------------------------------------------------------------------------- #
# Pipeline
# --------------------------------------------------------------------------- #
def ensure_default_stages(organization) -> None:
    if not PipelineStage.objects.filter(organization=organization).exists():
        PipelineStage.objects.bulk_create([
            PipelineStage(organization=organization, name=name, kind=kind, probability=prob, position=i)
            for i, (name, kind, prob) in enumerate(DEFAULT_STAGES)
        ])


def list_stages(organization):
    ensure_default_stages(organization)
    return PipelineStage.objects.filter(organization=organization)


def _get_stage(organization, stage_id) -> PipelineStage:
    stage = PipelineStage.objects.filter(organization=organization, id=stage_id).first()
    if stage is None:
        raise NotFoundError("Étape introuvable.", code="stage_not_found")
    return stage


def _audit_pipeline(membership, action, stage, request):
    record(action, actor=membership.user, organization=membership.organization, resource_type="pipeline_stage",
           resource_id=stage.id, metadata={"name": stage.name, "kind": stage.kind}, request=request)


@transaction.atomic
def create_stage(membership, *, name: str, kind: str, probability: int, request=None) -> PipelineStage:
    org = membership.organization
    ensure_default_stages(org)
    if PipelineStage.objects.filter(organization=org, name__iexact=name).exists():
        raise ConflictError("Une étape porte déjà ce nom.", code="stage_exists")
    if PipelineStage.objects.filter(organization=org).count() >= 20:
        raise ConflictError("20 étapes maximum.", code="stage_limit")
    position = (PipelineStage.objects.filter(organization=org).aggregate(m=Max("position"))["m"] or 0) + 1
    stage = PipelineStage.objects.create(organization=org, name=name, kind=kind, probability=probability,
                                         position=position)
    _audit_pipeline(membership, "relancefx.stage_created", stage, request)
    return stage


@transaction.atomic
def update_stage(membership, stage: PipelineStage, data: dict, request=None) -> PipelineStage:
    if "kind" in data and data["kind"] != stage.kind:
        if stage.leads.exists():
            raise ConflictError("Impossible de changer le type d'une étape qui contient des opportunités.",
                                code="stage_in_use")
        _assert_kinds_remain(stage.organization, exclude=stage)
    if "name" in data and PipelineStage.objects.filter(organization=stage.organization, name__iexact=data["name"]
                                                       ).exclude(id=stage.id).exists():
        raise ConflictError("Une étape porte déjà ce nom.", code="stage_exists")
    for field, value in data.items():
        setattr(stage, field, value)
    stage.save()
    _audit_pipeline(membership, "relancefx.stage_updated", stage, request)
    return stage


def _assert_kinds_remain(organization, *, exclude: PipelineStage) -> None:
    kinds = set(PipelineStage.objects.filter(organization=organization).exclude(id=exclude.id)
                .values_list("kind", flat=True))
    if not {PipelineStage.Kind.OPEN, PipelineStage.Kind.WON, PipelineStage.Kind.LOST} <= kinds:
        raise ConflictError("Le pipeline doit garder au moins une étape en cours, une gagnée et une perdue.",
                            code="stage_kind_required")


@transaction.atomic
def delete_stage(membership, stage: PipelineStage, request=None) -> None:
    if stage.leads.exists():
        raise ConflictError("Déplacez d'abord les opportunités de cette étape.", code="stage_in_use")
    _assert_kinds_remain(stage.organization, exclude=stage)
    _audit_pipeline(membership, "relancefx.stage_deleted", stage, request)
    stage.delete()


@transaction.atomic
def reorder_stages(membership, stage_ids: list) -> None:
    org = membership.organization
    current = {str(s) for s in PipelineStage.objects.filter(organization=org).values_list("id", flat=True)}
    if {str(s) for s in stage_ids} != current or len(stage_ids) != len(current):
        raise DomainError("La liste doit contenir exactement toutes les étapes.", code="stage_order_invalid")
    for position, stage_id in enumerate(stage_ids):
        PipelineStage.objects.filter(organization=org, id=stage_id).update(position=position)


# --------------------------------------------------------------------------- #
# Opportunités
# --------------------------------------------------------------------------- #
def visible_leads(membership):
    qs = (Lead.objects.filter(organization=membership.organization)
          .select_related("contact", "stage", "owner"))
    if not has_perm(membership, "relancefx.view_all"):
        qs = qs.filter(owner=membership.user)
    return qs


def get_lead(membership, lead_id) -> Lead:
    lead = visible_leads(membership).filter(id=lead_id).first()
    if lead is None:
        raise NotFoundError("Opportunité introuvable.", code="lead_not_found")
    return lead


def _log(lead: Lead, kind: str, author, body: str = "", **metadata) -> LeadActivity:
    return LeadActivity.objects.create(organization_id=lead.organization_id, lead=lead, kind=kind, body=body,
                                       metadata=metadata, author=author)


def _resolve_owner(membership, owner_id):
    """Un membre sans `view_all` ne peut attribuer une opportunité qu'à lui-même."""
    if owner_id is None or str(owner_id) == str(membership.user.id):
        return membership.user
    if not has_perm(membership, "relancefx.view_all"):
        raise ForbiddenError("Vous ne pouvez attribuer une opportunité qu'à vous-même.", code="assign_forbidden")
    return resolve_assignee(membership.organization, owner_id, permission="relancefx.view")


def _apply_stage(lead: Lead, stage: PipelineStage, lost_reason: str = "") -> None:
    lead.stage = stage
    lead.status = stage.kind
    now = timezone.now()
    lead.won_at = now if stage.kind == PipelineStage.Kind.WON else None
    lead.lost_at = now if stage.kind == PipelineStage.Kind.LOST else None
    lead.lost_reason = lost_reason if stage.kind == PipelineStage.Kind.LOST else ""


@transaction.atomic
def create_lead(membership, data: dict, request=None) -> Lead:
    org = membership.organization
    Organization.objects.select_for_update().get(pk=org.pk)  # quota exact sous concurrence
    limit = get_module_limit(org, MODULE, "max_leads")
    if limit is not None and Lead.objects.filter(organization=org).count() >= limit:
        raise ConflictError("Quota d'opportunités de votre offre atteint.", code="quota_reached",
                            details={"max_leads": limit})

    contact = get_contact(org, data["contact_id"])
    if data.get("stage_id"):
        stage = _get_stage(org, data["stage_id"])
    else:
        stage = list_stages(org).filter(kind=PipelineStage.Kind.OPEN).first()
    owner = _resolve_owner(membership, data.get("owner_id"))

    lead = Lead(organization=org, contact=contact, title=data["title"], value=data.get("value") or Decimal("0"),
                currency=data.get("currency") or org.default_currency, owner=owner,
                source=data.get("source") or Lead.Source.MANUAL, source_reference=data.get("source_reference"),
                expected_close_date=data.get("expected_close_date"), created_by=membership.user)
    _apply_stage(lead, stage)
    lead.full_clean()
    lead.save()
    _log(lead, LeadActivity.Kind.CREATED, membership.user, stage=stage.name)
    if owner.id != membership.user.id:
        notify(owner, "Nouvelle opportunité", f"{lead.title} vous a été attribuée.", organization=org,
               link=f"/apps/relancefx/leads/{lead.id}")
    publish("lead.created", {"lead_id": str(lead.id), "contact_id": str(contact.id), "source": lead.source,
                             "source_reference": str(lead.source_reference) if lead.source_reference else None,
                             "owner_id": str(owner.id), "title": lead.title}, organization_id=org.id)
    return lead


@transaction.atomic
def update_lead(membership, lead: Lead, data: dict) -> Lead:
    data = dict(data)
    if "contact_id" in data:
        lead.contact = get_contact(lead.organization, data.pop("contact_id"))
    if "owner_id" in data:
        new_owner = _resolve_owner(membership, data.pop("owner_id"))
        if new_owner.id != lead.owner_id:
            lead.owner = new_owner
            _log(lead, LeadActivity.Kind.ASSIGNED, membership.user, owner=new_owner.full_name or new_owner.email)
            if new_owner.id != membership.user.id:
                notify(new_owner, "Opportunité attribuée", f"{lead.title} vous a été attribuée.",
                       organization=lead.organization, link=f"/apps/relancefx/leads/{lead.id}")
    for field, value in data.items():
        setattr(lead, field, value)
    lead.full_clean()
    lead.save()
    return lead


@transaction.atomic
def move_lead(membership, lead: Lead, stage_id, lost_reason: str = "") -> Lead:
    stage = _get_stage(lead.organization, stage_id)
    if stage.id == lead.stage_id:
        return lead
    previous = lead.stage
    _apply_stage(lead, stage, lost_reason)
    lead.save()

    kind = {PipelineStage.Kind.WON: LeadActivity.Kind.WON, PipelineStage.Kind.LOST: LeadActivity.Kind.LOST}.get(
        stage.kind, LeadActivity.Kind.STAGE_CHANGED)
    _log(lead, kind, membership.user, body=lead.lost_reason, **{"from": previous.name, "to": stage.name})

    payload = {"lead_id": str(lead.id), "contact_id": str(lead.contact_id), "title": lead.title,
               "owner_id": str(lead.owner_id) if lead.owner_id else None, "from": previous.name,
               "to": stage.name, "status": lead.status, "value": str(lead.value), "currency": lead.currency,
               "source": lead.source,
               "source_reference": str(lead.source_reference) if lead.source_reference else None}
    publish("lead.stage_changed", payload, organization_id=lead.organization_id)
    if stage.kind == PipelineStage.Kind.WON:
        # Nom d'événement de la spécification : BillFX y prépare un devis brouillon.
        publish("lead.converted", payload, organization_id=lead.organization_id)
    elif stage.kind == PipelineStage.Kind.LOST:
        publish("lead.lost", payload, organization_id=lead.organization_id)
    return lead


def add_note(membership, lead: Lead, body: str) -> LeadActivity:
    activity = _log(lead, LeadActivity.Kind.NOTE, membership.user, body=body)
    Lead.objects.filter(id=lead.id).update(updated_at=timezone.now())
    return activity


@transaction.atomic
def delete_lead(membership, lead: Lead, request=None) -> None:
    if not has_perm(membership, "relancefx.view_all"):
        raise ForbiddenError("Seuls les responsables peuvent supprimer une opportunité.", code="delete_forbidden")
    record("relancefx.lead_deleted", actor=membership.user, organization=lead.organization, resource_type="lead",
           resource_id=lead.id, metadata={"title": lead.title, "value": str(lead.value)}, request=request)
    lead.delete()


# --------------------------------------------------------------------------- #
# Relances
# --------------------------------------------------------------------------- #
def visible_followups(membership):
    qs = FollowUp.objects.filter(organization=membership.organization).select_related(
        "lead", "lead__contact", "assigned_to")
    if not has_perm(membership, "relancefx.view_all"):
        qs = qs.filter(Q(assigned_to=membership.user) | Q(lead__owner=membership.user))
    return qs


def get_followup(membership, followup_id) -> FollowUp:
    fu = visible_followups(membership).filter(id=followup_id).first()
    if fu is None:
        raise NotFoundError("Relance introuvable.", code="followup_not_found")
    return fu


def filter_followups(qs, scope: str):
    now = timezone.now()
    start_of_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    end_of_day = start_of_day + timedelta(days=1)
    if scope == "overdue":
        return qs.filter(done_at__isnull=True, due_at__lt=now)
    if scope == "today":
        return qs.filter(done_at__isnull=True, due_at__gte=start_of_day, due_at__lt=end_of_day)
    if scope == "upcoming":
        return qs.filter(done_at__isnull=True, due_at__gte=now)
    if scope == "done":
        return qs.filter(done_at__isnull=False).order_by("-done_at")
    return qs.filter(done_at__isnull=True)


def _resolve_followup_assignee(membership, assigned_to_id):
    if assigned_to_id is None or str(assigned_to_id) == str(membership.user.id):
        return membership.user
    if not has_perm(membership, "relancefx.view_all"):
        raise ForbiddenError("Vous ne pouvez planifier une relance que pour vous-même.", code="assign_forbidden")
    return resolve_assignee(membership.organization, assigned_to_id, permission="relancefx.view")


@transaction.atomic
def create_followup(membership, lead: Lead, data: dict) -> FollowUp:
    assignee = _resolve_followup_assignee(membership, data.get("assigned_to_id"))
    fu = FollowUp.objects.create(organization_id=lead.organization_id, lead=lead, kind=data["kind"],
                                 title=data["title"], due_at=data["due_at"], notes=data.get("notes", ""),
                                 assigned_to=assignee, created_by=membership.user)
    if assignee.id != membership.user.id:
        notify(assignee, "Relance planifiée", f"{fu.title} — {lead.title}", organization=lead.organization,
               link="/apps/relancefx/followups")
    return fu


@transaction.atomic
def update_followup(membership, fu: FollowUp, data: dict) -> FollowUp:
    data = dict(data)
    if "assigned_to_id" in data:
        fu.assigned_to = _resolve_followup_assignee(membership, data.pop("assigned_to_id"))
    for field, value in data.items():
        setattr(fu, field, value)
    fu.save()
    return fu


@transaction.atomic
def complete_followup(membership, fu: FollowUp, notes: str = "") -> FollowUp:
    if fu.done_at:
        raise ConflictError("Cette relance est déjà terminée.", code="followup_done")
    fu.done_at = timezone.now()
    fu.done_by = membership.user
    if notes:
        fu.notes = f"{fu.notes}\n{notes}".strip()[:2000]
    fu.save()
    _log(fu.lead, LeadActivity.Kind.FOLLOWUP_DONE, membership.user, body=notes, title=fu.title, followup_kind=fu.kind)
    return fu


# --------------------------------------------------------------------------- #
# Statistiques
# --------------------------------------------------------------------------- #
def stats(membership) -> dict:
    leads = visible_leads(membership)
    now = timezone.now()
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    since = now - timedelta(days=90)
    currency = membership.organization.default_currency

    open_leads = leads.filter(status=Lead.Status.OPEN)
    won_month = leads.filter(status=Lead.Status.WON, won_at__gte=month_start)
    won_90 = leads.filter(status=Lead.Status.WON, won_at__gte=since).count()
    lost_90 = leads.filter(status=Lead.Status.LOST, lost_at__gte=since).count()
    my_followups = FollowUp.objects.filter(organization=membership.organization, assigned_to=membership.user)

    by_stage = {row["stage"]: row for row in open_leads.filter(currency=currency).values("stage")
                .annotate(count=Count("id"), value=Sum("value"))}
    return {
        "currency": currency,
        "open": {"count": open_leads.count(),
                 "value": str(open_leads.filter(currency=currency).aggregate(v=Sum("value"))["v"] or 0)},
        "won_this_month": {"count": won_month.count(),
                           "value": str(won_month.filter(currency=currency).aggregate(v=Sum("value"))["v"] or 0)},
        "conversion_rate_90d": round(won_90 / (won_90 + lost_90) * 100) if (won_90 + lost_90) else None,
        "followups": {"overdue": filter_followups(my_followups, "overdue").count(),
                      "today": filter_followups(my_followups, "today").count()},
        "stages": [{"id": str(s.id), "name": s.name, "count": by_stage.get(s.id, {}).get("count", 0),
                    "value": str(by_stage.get(s.id, {}).get("value") or 0)}
                   for s in list_stages(membership.organization).filter(kind=PipelineStage.Kind.OPEN)],
    }
