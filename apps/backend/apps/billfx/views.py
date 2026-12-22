"""
API BillFX. Toutes les routes exigent le module `billfx` utilisable par l'organisation.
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
from .models import Document, Payment
from .serializers import (
    BillingSettingsSerializer,
    BillingSettingsWriteSerializer,
    CancelReasonSerializer,
    DocumentCreateSerializer,
    DocumentSerializer,
    DocumentSummarySerializer,
    DocumentUpdateSerializer,
    PaymentCreateSerializer,
    PaymentSerializer,
    ProductSerializer,
    ProductWriteSerializer,
)

TAG = ["billfx"]


class BillFXView(APIView):
    permission_classes = [OrganizationPermission]
    required_module = "billfx"


class BillFXListView(ListAPIView):
    permission_classes = [OrganizationPermission]
    required_module = "billfx"


def _detail(membership, document_id) -> Response:
    return Response(DocumentSerializer(services.get_document(membership, document_id)).data)


# ------------------------------------------------------------------ Paramètres
class SettingsView(BillFXView):
    required_permissions = {"GET": "billfx.view", "PATCH": "billfx.settings"}

    @extend_schema(responses=BillingSettingsSerializer, tags=TAG)
    def get(self, request, organization_id):
        return Response(BillingSettingsSerializer(services.get_settings(request.organization)).data)

    @extend_schema(request=BillingSettingsWriteSerializer, responses=BillingSettingsSerializer, tags=TAG)
    def patch(self, request, organization_id):
        s = BillingSettingsWriteSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        obj = services.update_settings(request.membership, s.validated_data, request=request)
        return Response(BillingSettingsSerializer(obj).data)


# ------------------------------------------------------------------ Catalogue
class ProductListCreateView(BillFXListView):
    serializer_class = ProductSerializer
    required_permissions = {"GET": "billfx.view", "POST": "billfx.manage"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("q", str), OpenApiParameter("archived", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        p = self.request.query_params
        return services.search_products(self.request.organization, q=p.get("q", ""),
                                        archived=p.get("archived") == "true")

    @extend_schema(request=ProductWriteSerializer, responses={201: ProductSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = ProductWriteSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        product = services.create_product(request.membership, s.validated_data)
        return Response(ProductSerializer(product).data, status=status.HTTP_201_CREATED)


class ProductDetailView(BillFXView):
    required_permissions = {"PATCH": "billfx.manage"}

    @extend_schema(request=ProductWriteSerializer, responses=ProductSerializer, tags=TAG)
    def patch(self, request, organization_id, product_id):
        product = services.get_product(request.organization, product_id)
        s = ProductWriteSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(ProductSerializer(services.update_product(product, s.validated_data)).data)


# ------------------------------------------------------------------ Documents
class DocumentListCreateView(BillFXListView):
    serializer_class = DocumentSummarySerializer
    required_permissions = {"GET": "billfx.view", "POST": "billfx.manage"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter(p, str) for p in
                                         ("kind", "status", "contact", "q", "source_reference", "owner")]
                   + [OpenApiParameter("overdue", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.visible_documents(self.request.membership)
        p = self.request.query_params
        if p.get("kind") in Document.Kind.values:
            qs = qs.filter(kind=p["kind"])
        if p.get("status") in Document.Status.values:
            qs = qs.filter(status=p["status"])
        for param, field in (("contact", "contact_id"), ("source_reference", "source_reference")):
            if p.get(param):
                try:
                    qs = qs.filter(**{field: uuid.UUID(p[param])})
                except ValueError:  # identifiant mal formé => aucun résultat
                    return qs.none()
        if p.get("owner") == "me":
            qs = qs.filter(owner=self.request.user)
        if p.get("overdue") == "true":
            qs = qs.filter(kind=Document.Kind.INVOICE, status__in=services.OPEN_INVOICE_STATUSES,
                           due_date__lt=services.today_for(self.request.organization))
        q = p.get("q", "").strip()[:100]
        if q:
            qs = qs.filter(Q(number__icontains=q) | Q(contact__first_name__icontains=q)
                           | Q(contact__last_name__icontains=q) | Q(contact__company_name__icontains=q))
        return qs

    @extend_schema(request=DocumentCreateSerializer, responses={201: DocumentSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = DocumentCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        document = services.create_document(request.membership, s.validated_data, request=request)
        return Response(DocumentSerializer(services.get_document(request.membership, document.id)).data,
                        status=status.HTTP_201_CREATED)


class DocumentDetailView(BillFXView):
    required_permissions = {"GET": "billfx.view", "PATCH": "billfx.manage", "DELETE": "billfx.manage"}

    @extend_schema(responses=DocumentSerializer, tags=TAG)
    def get(self, request, organization_id, document_id):
        return _detail(request.membership, document_id)

    @extend_schema(request=DocumentUpdateSerializer, responses=DocumentSerializer, tags=TAG)
    def patch(self, request, organization_id, document_id):
        s = DocumentUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        document = services.get_document(request.membership, document_id, lock=True)
        services.update_document(request.membership, document, s.validated_data)
        return _detail(request.membership, document_id)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, document_id):
        services.delete_document(request.membership, services.get_document(request.membership, document_id),
                                 request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class _DocumentActionView(BillFXView):
    """Action simple sur un document : verrouille la ligne puis délègue à `service`.

    (Pas « action » : DRF réserve `view.action` aux ViewSets et drf-spectacular le lit.)
    """

    required_permissions = {"POST": "billfx.manage"}
    service = None

    @extend_schema(request=None, responses=DocumentSerializer, tags=TAG)
    def post(self, request, organization_id, document_id):
        document = services.get_document(request.membership, document_id, lock=True)
        result = type(self).service(request.membership, document)
        return _detail(request.membership, result.id)


class QuoteSendView(_DocumentActionView):
    service = services.send_quote


class QuoteAcceptView(_DocumentActionView):
    service = services.accept_quote


class QuoteDeclineView(_DocumentActionView):
    service = services.decline_quote


class QuoteConvertView(_DocumentActionView):
    """Renvoie la FACTURE brouillon créée."""

    service = services.convert_quote


class DuplicateView(_DocumentActionView):
    """Renvoie le NOUVEAU brouillon."""

    service = services.duplicate_document


class InvoiceIssueView(BillFXView):
    required_permissions = {"POST": "billfx.manage"}

    @extend_schema(request=None, responses=DocumentSerializer, tags=TAG)
    def post(self, request, organization_id, document_id):
        document = services.get_document(request.membership, document_id, lock=True)
        services.issue_invoice(request.membership, document, request=request)
        return _detail(request.membership, document_id)


class InvoiceCancelView(BillFXView):
    """Annule une facture émise et renvoie l'AVOIR créé."""

    required_permissions = {"POST": "billfx.cancel"}

    @extend_schema(request=CancelReasonSerializer, responses={201: DocumentSerializer}, tags=TAG)
    def post(self, request, organization_id, document_id):
        s = CancelReasonSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        document = services.get_document(request.membership, document_id, lock=True)
        credit_note = services.cancel_invoice(request.membership, document, s.validated_data["reason"],
                                              request=request)
        return Response(DocumentSerializer(services.get_document(request.membership, credit_note.id)).data,
                        status=status.HTTP_201_CREATED)


# ------------------------------------------------------------------ Paiements
class DocumentPaymentsView(BillFXView):
    required_permissions = {"GET": "billfx.view", "POST": "billfx.payments"}

    @extend_schema(responses=PaymentSerializer(many=True), tags=TAG)
    def get(self, request, organization_id, document_id):
        document = services.get_document(request.membership, document_id)
        qs = Payment.objects.filter(invoice=document).select_related("invoice", "invoice__contact", "recorded_by")
        return Response(PaymentSerializer(qs, many=True).data)

    @extend_schema(request=PaymentCreateSerializer, responses={201: PaymentSerializer}, tags=TAG)
    def post(self, request, organization_id, document_id):
        s = PaymentCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        payment = services.record_payment(request.membership, document_id, s.validated_data, request=request)
        return Response(PaymentSerializer(payment).data, status=status.HTTP_201_CREATED)


class PaymentListView(BillFXListView):
    serializer_class = PaymentSerializer
    required_permissions = {"GET": "billfx.view"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("method", str), OpenApiParameter("voided", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.visible_payments(self.request.membership)
        p = self.request.query_params
        if p.get("method") in Payment.Method.values:
            qs = qs.filter(method=p["method"])
        if p.get("voided") != "true":
            qs = qs.filter(voided_at__isnull=True)
        return qs


class PaymentVoidView(BillFXView):
    required_permissions = {"POST": "billfx.payments"}

    @extend_schema(request=CancelReasonSerializer, responses=PaymentSerializer, tags=TAG)
    def post(self, request, organization_id, payment_id):
        s = CancelReasonSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        payment = services.void_payment(request.membership, payment_id, s.validated_data["reason"], request=request)
        return Response(PaymentSerializer(services.get_payment(request.membership, payment.id)).data)


# ------------------------------------------------------------------ Tableau de bord
class StatsView(BillFXView):
    required_permissions = {"GET": "billfx.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id):
        return Response(services.stats(request.membership))


class AssignableMembersView(BillFXView):
    """Membres pouvant être responsables d'un document (informations minimales)."""

    required_permissions = {"GET": "billfx.view"}

    @extend_schema(responses=UserPublicSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        return Response(UserPublicSerializer(members_with_permission(request.organization, "billfx.view"),
                                             many=True).data)
