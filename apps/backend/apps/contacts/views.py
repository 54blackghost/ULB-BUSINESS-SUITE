"""
API Contacts. Accessible dès que RelanceFX, TeamBox OU BillFX est utilisable par l'organisation.
"""

from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission

from . import services
from .serializers import ContactSerializer, ContactWriteSerializer

CONTACT_MODULES = ("relancefx", "teambox", "billfx")


class ContactListCreateView(ListAPIView):
    serializer_class = ContactSerializer
    permission_classes = [OrganizationPermission]
    required_module = CONTACT_MODULES
    required_permissions = {"GET": "contacts.view", "POST": "contacts.manage"}

    @extend_schema(tags=["contacts"], parameters=[OpenApiParameter("q", str), OpenApiParameter("archived", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        params = self.request.query_params
        return services.search(self.request.organization, q=params.get("q", ""),
                               archived=params.get("archived") in ("1", "true"))

    @extend_schema(request=ContactWriteSerializer, responses={201: ContactSerializer}, tags=["contacts"],
                   parameters=[OpenApiParameter("allow_duplicate", bool)])
    def post(self, request, organization_id):
        serializer = ContactWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        contact = services.create_contact(request.membership, serializer.validated_data, request=request,
                                          allow_duplicate=request.query_params.get("allow_duplicate") == "true")
        return Response(ContactSerializer(contact).data, status=status.HTTP_201_CREATED)


class ContactDetailView(APIView):
    permission_classes = [OrganizationPermission]
    required_module = CONTACT_MODULES
    required_permissions = {"GET": "contacts.view", "PATCH": "contacts.manage", "DELETE": "contacts.manage"}

    @extend_schema(responses=ContactSerializer, tags=["contacts"])
    def get(self, request, organization_id, contact_id):
        contact = services.get_contact(request.organization, contact_id, include_archived=True)
        return Response(ContactSerializer(contact).data)

    @extend_schema(request=ContactWriteSerializer, responses=ContactSerializer, tags=["contacts"])
    def patch(self, request, organization_id, contact_id):
        contact = services.get_contact(request.organization, contact_id)
        serializer = ContactWriteSerializer(contact, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        contact = services.update_contact(request.membership, contact, serializer.validated_data)
        return Response(ContactSerializer(contact).data)

    @extend_schema(responses={204: None}, tags=["contacts"])
    def delete(self, request, organization_id, contact_id):
        services.archive_contact(request.membership, services.get_contact(request.organization, contact_id),
                                 request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
