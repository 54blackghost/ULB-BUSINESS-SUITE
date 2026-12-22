"""API TeamBox. Toutes les routes exigent le module `teambox` utilisable par l'organisation."""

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
from .models import Conversation
from .serializers import (
    AssignSerializer,
    ConversationCreateSerializer,
    ConversationSerializer,
    ConversationUpdateSerializer,
    MessageCreateSerializer,
    MessageSerializer,
)

TAG = ["teambox"]


class ConversationListCreateView(ListAPIView):
    serializer_class = ConversationSerializer
    permission_classes = [OrganizationPermission]
    required_module = "teambox"
    required_permissions = {"GET": "teambox.view", "POST": "teambox.reply"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter(p, str) for p in
                                         ("status", "assignee", "channel", "contact", "q")])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.visible_conversations(self.request.membership)
        p = self.request.query_params
        if p.get("status") in Conversation.Status.values:
            qs = qs.filter(status=p["status"])
        elif p.get("status") != "all":
            qs = qs.exclude(status=Conversation.Status.CLOSED)
        if p.get("assignee") == "me":
            qs = qs.filter(assigned_to=self.request.user)
        elif p.get("assignee") == "unassigned":
            qs = qs.filter(assigned_to__isnull=True)
        if p.get("channel") in Conversation.Channel.values:
            qs = qs.filter(channel=p["channel"])
        if p.get("contact"):
            try:
                qs = qs.filter(contact_id=uuid.UUID(p["contact"]))
            except ValueError:
                return qs.none()
        q = p.get("q", "").strip()[:100]
        if q:
            qs = qs.filter(Q(subject__icontains=q) | Q(contact__first_name__icontains=q)
                           | Q(contact__last_name__icontains=q) | Q(contact__company_name__icontains=q)
                           | Q(last_message_preview__icontains=q))
        return qs

    @extend_schema(request=ConversationCreateSerializer, responses={201: ConversationSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = ConversationCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        conversation, _ = services.create_conversation(request.membership, s.validated_data)
        return Response(ConversationSerializer(conversation).data, status=status.HTTP_201_CREATED)


class _TeamBoxView(APIView):
    permission_classes = [OrganizationPermission]
    required_module = "teambox"


class ConversationDetailView(_TeamBoxView):
    required_permissions = {"GET": "teambox.view", "PATCH": "teambox.reply"}

    @extend_schema(responses=ConversationSerializer, tags=TAG)
    def get(self, request, organization_id, conversation_id):
        return Response(ConversationSerializer(services.get_conversation(request.membership, conversation_id)).data)

    @extend_schema(request=ConversationUpdateSerializer, responses=ConversationSerializer, tags=TAG)
    def patch(self, request, organization_id, conversation_id):
        conversation = services.get_conversation(request.membership, conversation_id)
        s = ConversationUpdateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        conversation = services.update_conversation(request.membership, conversation, s.validated_data)
        return Response(ConversationSerializer(conversation).data)


class ConversationAssignView(_TeamBoxView):
    required_permissions = {"POST": "teambox.reply"}

    @extend_schema(request=AssignSerializer, responses=ConversationSerializer, tags=TAG)
    def post(self, request, organization_id, conversation_id):
        conversation = services.get_conversation(request.membership, conversation_id)
        s = AssignSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        conversation = services.assign(request.membership, conversation, s.validated_data["user_id"])
        return Response(ConversationSerializer(conversation).data)


class MessageListCreateView(_TeamBoxView):
    required_permissions = {"GET": "teambox.view", "POST": "teambox.reply"}

    @extend_schema(responses=MessageSerializer(many=True), tags=TAG)
    def get(self, request, organization_id, conversation_id):
        conversation = services.get_conversation(request.membership, conversation_id)
        messages = conversation.messages.select_related("author").order_by("-created_at")[:300]
        return Response(MessageSerializer(reversed(list(messages)), many=True).data)

    @extend_schema(request=MessageCreateSerializer, responses={201: MessageSerializer}, tags=TAG)
    def post(self, request, organization_id, conversation_id):
        conversation = services.get_conversation(request.membership, conversation_id)
        s = MessageCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        message = services.post_message(request.membership, conversation, **s.validated_data)
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


class TeamBoxStatsView(_TeamBoxView):
    required_permissions = {"GET": "teambox.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id):
        return Response(services.stats(request.membership))


class AgentListView(_TeamBoxView):
    """Membres ayant accès à TeamBox (pour l'assignation). Informations minimales uniquement."""

    required_permissions = {"GET": "teambox.view"}

    @extend_schema(responses=UserPublicSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        users = members_with_permission(request.organization, "teambox.view")
        return Response(UserPublicSerializer(users, many=True).data)
