"""
API RelanceFX. Toutes les routes exigent le module `relancefx` utilisable par l'organisation.
Les vues délèguent la visibilité et les règles métier à services.py.
"""

import uuid

from django.db.models import Q
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission
from apps.identity.serializers import UserPublicSerializer
from apps.organizations.services import members_with_permission

from . import services
from .models import Lead
from .serializers import (
    ActivitySerializer,
    FollowUpCompleteSerializer,
    FollowUpSerializer,
    FollowUpWriteSerializer,
    LeadCreateSerializer,
    LeadMoveSerializer,
    LeadSerializer,
    LeadUpdateSerializer,
    NoteSerializer,
    StageOrderSerializer,
    StageSerializer,
    StageWriteSerializer,
)

TAG = ["relancefx"]


class RelanceFXView(APIView):
    permission_classes = [OrganizationPermission]
    required_module = "relancefx"


class RelanceFXListView(ListAPIView):
    permission_classes = [OrganizationPermission]
    required_module = "relancefx"


# ------------------------------------------------------------------ Étapes
class StageListCreateView(RelanceFXView):
    required_permissions = {"GET": "relancefx.view", "POST": "relancefx.pipeline"}

    @extend_schema(responses=StageSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        return Response(StageSerializer(services.list_stages(request.organization), many=True).data)

    @extend_schema(request=StageWriteSerializer, responses={201: StageSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = StageWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        stage = services.create_stage(request.membership, request=request, **s.validated_data)
        return Response(StageSerializer(stage).data, status=status.HTTP_201_CREATED)


class StageDetailView(RelanceFXView):
    required_permissions = {"PATCH": "relancefx.pipeline", "DELETE": "relancefx.pipeline"}

    @extend_schema(request=StageWriteSerializer, responses=StageSerializer, tags=TAG)
    def patch(self, request, organization_id, stage_id):
        stage = services._get_stage(request.organization, stage_id)
        s = StageWriteSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(StageSerializer(services.update_stage(request.membership, stage, s.validated_data,
                                                              request=request)).data)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, stage_id):
        services.delete_stage(request.membership, services._get_stage(request.organization, stage_id),
                              request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class StageReorderView(RelanceFXView):
    required_permissions = {"POST": "relancefx.pipeline"}

    @extend_schema(request=StageOrderSerializer, responses=StageSerializer(many=True), tags=TAG)
    def post(self, request, organization_id):
        s = StageOrderSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        services.reorder_stages(request.membership, s.validated_data["stage_ids"])
        return Response(StageSerializer(services.list_stages(request.organization), many=True).data)


# ------------------------------------------------------------------ Opportunités
class LeadListCreateView(RelanceFXListView):
    serializer_class = LeadSerializer
    required_permissions = {"GET": "relancefx.view", "POST": "relancefx.manage"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter(p, str) for p in
                                         ("q", "status", "stage", "contact", "owner", "source_reference")])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.visible_leads(self.request.membership)
        p = self.request.query_params
        if p.get("status") in Lead.Status.values:
            qs = qs.filter(status=p["status"])
        for param, field in (("stage", "stage_id"), ("contact", "contact_id"), ("source_reference",
                                                                                 "source_reference")):
            if p.get(param):
                try:
                    qs = qs.filter(**{field: uuid.UUID(p[param])})
                except ValueError:  # identifiant mal formé => aucun résultat
                    return qs.none()
        if p.get("owner") == "me":
            qs = qs.filter(owner=self.request.user)
        q = p.get("q", "").strip()[:100]
        if q:
            qs = qs.filter(Q(title__icontains=q) | Q(contact__first_name__icontains=q)
                           | Q(contact__last_name__icontains=q) | Q(contact__company_name__icontains=q))
        return qs

    @extend_schema(request=LeadCreateSerializer, responses={201: LeadSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = LeadCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        lead = services.create_lead(request.membership, s.validated_data, request=request)
        return Response(LeadSerializer(lead).data, status=status.HTTP_201_CREATED)


class LeadDetailView(RelanceFXView):
    required_permissions = {"GET": "relancefx.view", "PATCH": "relancefx.manage", "DELETE": "relancefx.manage"}

    @extend_schema(responses=LeadSerializer, tags=TAG)
    def get(self, request, organization_id, lead_id):
        return Response(LeadSerializer(services.get_lead(request.membership, lead_id)).data)

    @extend_schema(request=LeadUpdateSerializer, responses=LeadSerializer, tags=TAG)
    def patch(self, request, organization_id, lead_id):
        lead = services.get_lead(request.membership, lead_id)
        s = LeadUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(LeadSerializer(services.update_lead(request.membership, lead, s.validated_data)).data)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, lead_id):
        services.delete_lead(request.membership, services.get_lead(request.membership, lead_id), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class LeadMoveView(RelanceFXView):
    required_permissions = {"POST": "relancefx.manage"}

    @extend_schema(request=LeadMoveSerializer, responses=LeadSerializer, tags=TAG)
    def post(self, request, organization_id, lead_id):
        lead = services.get_lead(request.membership, lead_id)
        s = LeadMoveSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(LeadSerializer(services.move_lead(request.membership, lead, **s.validated_data)).data)


class LeadActivityView(RelanceFXView):
    required_permissions = {"GET": "relancefx.view", "POST": "relancefx.manage"}

    @extend_schema(responses=ActivitySerializer(many=True), tags=TAG)
    def get(self, request, organization_id, lead_id):
        lead = services.get_lead(request.membership, lead_id)
        return Response(ActivitySerializer(lead.activities.select_related("author")[:200], many=True).data)

    @extend_schema(request=NoteSerializer, responses={201: ActivitySerializer}, tags=TAG)
    def post(self, request, organization_id, lead_id):
        lead = services.get_lead(request.membership, lead_id)
        s = NoteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        activity = services.add_note(request.membership, lead, s.validated_data["body"])
        return Response(ActivitySerializer(activity).data, status=status.HTTP_201_CREATED)


class LeadFollowUpView(RelanceFXView):
    required_permissions = {"GET": "relancefx.view", "POST": "relancefx.manage"}

    @extend_schema(responses=FollowUpSerializer(many=True), tags=TAG)
    def get(self, request, organization_id, lead_id):
        lead = services.get_lead(request.membership, lead_id)
        qs = lead.followups.select_related("lead", "lead__contact", "assigned_to").order_by("done_at", "due_at")
        return Response(FollowUpSerializer(qs, many=True).data)

    @extend_schema(request=FollowUpWriteSerializer, responses={201: FollowUpSerializer}, tags=TAG)
    def post(self, request, organization_id, lead_id):
        lead = services.get_lead(request.membership, lead_id)
        s = FollowUpWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        fu = services.create_followup(request.membership, lead, s.validated_data)
        return Response(FollowUpSerializer(fu).data, status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------ Relances
class FollowUpListView(RelanceFXListView):
    serializer_class = FollowUpSerializer
    required_permissions = {"GET": "relancefx.view"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("scope", str, enum=["open", "overdue", "today",
                                                                                "upcoming", "done"]),
                                         OpenApiParameter("assignee", str, enum=["me", "all"])])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.visible_followups(self.request.membership)
        if self.request.query_params.get("assignee") != "all":
            qs = qs.filter(assigned_to=self.request.user)
        return services.filter_followups(qs, self.request.query_params.get("scope", "open"))


class FollowUpDetailView(RelanceFXView):
    required_permissions = {"PATCH": "relancefx.manage", "DELETE": "relancefx.manage"}

    @extend_schema(request=FollowUpWriteSerializer, responses=FollowUpSerializer, tags=TAG)
    def patch(self, request, organization_id, followup_id):
        fu = services.get_followup(request.membership, followup_id)
        s = FollowUpWriteSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(FollowUpSerializer(services.update_followup(request.membership, fu,
                                                                    s.validated_data)).data)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, followup_id):
        services.get_followup(request.membership, followup_id).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class FollowUpCompleteView(RelanceFXView):
    required_permissions = {"POST": "relancefx.manage"}

    @extend_schema(request=FollowUpCompleteSerializer, responses=FollowUpSerializer, tags=TAG)
    def post(self, request, organization_id, followup_id):
        fu = services.get_followup(request.membership, followup_id)
        s = FollowUpCompleteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        return Response(FollowUpSerializer(services.complete_followup(request.membership, fu,
                                                                      s.validated_data["notes"])).data)


# ------------------------------------------------------------------ Vue pipeline & stats
class PipelineView(RelanceFXView):
    """Données du tableau Kanban : étapes + opportunités visibles (en cours, et closes depuis 30 jours)."""

    required_permissions = {"GET": "relancefx.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id):
        from datetime import timedelta

        from django.utils import timezone

        since = timezone.now() - timedelta(days=30)
        leads = services.visible_leads(request.membership).filter(
            Q(status=Lead.Status.OPEN) | Q(won_at__gte=since) | Q(lost_at__gte=since))[:500]
        return Response({"stages": StageSerializer(services.list_stages(request.organization), many=True).data,
                         "leads": LeadSerializer(leads, many=True).data})


class StatsView(RelanceFXView):
    required_permissions = {"GET": "relancefx.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id):
        return Response(services.stats(request.membership))


class AssignableMembersView(RelanceFXView):
    """Membres pouvant être responsables d'une opportunité (informations minimales)."""

    required_permissions = {"GET": "relancefx.view"}

    @extend_schema(responses=UserPublicSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        return Response(UserPublicSerializer(members_with_permission(request.organization, "relancefx.view"),
                                             many=True).data)
