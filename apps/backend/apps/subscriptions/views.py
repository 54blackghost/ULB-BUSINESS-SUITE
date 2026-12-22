from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission

from . import services
from .models import Plan, SubscriptionInvoice
from .serializers import CheckoutSerializer, PlanSerializer, SubscriptionInvoiceSerializer, SubscriptionSerializer


def _public_plans():
    return Plan.objects.filter(is_active=True, is_public=True).prefetch_related("modules")


class PlanListView(APIView):
    @extend_schema(responses=PlanSerializer(many=True), tags=["subscriptions"])
    def get(self, request):
        return Response(PlanSerializer(_public_plans(), many=True).data)


class PlanDetailView(APIView):
    @extend_schema(responses=PlanSerializer, tags=["subscriptions"])
    def get(self, request, plan_code):
        return Response(PlanSerializer(get_object_or_404(_public_plans(), code=plan_code)).data)


class SubscriptionView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "subscriptions.view"}

    @extend_schema(responses=SubscriptionSerializer, tags=["subscriptions"])
    def get(self, request, organization_id):
        sub = services.get_live_subscription(request.organization)
        return Response(SubscriptionSerializer(sub).data if sub else None)


class CheckoutView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"POST": "subscriptions.manage"}

    @extend_schema(request=CheckoutSerializer, responses=SubscriptionSerializer, tags=["subscriptions"])
    def post(self, request, organization_id):
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        sub = services.change_plan(request.membership, serializer.validated_data["plan_code"], request=request)
        return Response(SubscriptionSerializer(sub).data)


class CancelView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"POST": "subscriptions.manage"}

    @extend_schema(request=None, responses=SubscriptionSerializer, tags=["subscriptions"])
    def post(self, request, organization_id):
        return Response(SubscriptionSerializer(services.cancel(request.membership, request=request)).data)


class InvoiceListView(ListAPIView):
    serializer_class = SubscriptionInvoiceSerializer
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "billing.view"}

    @extend_schema(tags=["subscriptions"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return SubscriptionInvoice.objects.filter(organization=self.request.organization).exclude(status="draft")
