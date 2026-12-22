from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission
from apps.subscriptions.services import entitled_module_codes

from . import services
from .models import Module
from .serializers import ModuleSerializer, OrganizationModuleSerializer


def _public_modules():
    return Module.objects.filter(is_public=True).exclude(status=Module.Status.RETIRED).prefetch_related("requires")


class ModuleListView(APIView):
    @extend_schema(responses=ModuleSerializer(many=True), tags=["modules"])
    def get(self, request):
        return Response(ModuleSerializer(_public_modules(), many=True).data)


class ModuleDetailView(APIView):
    @extend_schema(responses=ModuleSerializer, tags=["modules"])
    def get(self, request, module_code):
        return Response(ModuleSerializer(get_object_or_404(_public_modules(), code=module_code)).data)


class OrganizationModuleListView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "modules.view"}

    @extend_schema(responses=OrganizationModuleSerializer(many=True), tags=["modules"])
    def get(self, request, organization_id):
        ctx = {"entitled": entitled_module_codes(request.organization),
               "active": services.active_module_codes(request.organization)}
        return Response(OrganizationModuleSerializer(_public_modules(), many=True, context=ctx).data)


class _ModuleActionView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"POST": "modules.activate"}
    action = None

    @extend_schema(request=None, responses=OrganizationModuleSerializer, tags=["modules"])
    def post(self, request, organization_id, module_code):
        getattr(services, self.action)(request.membership, module_code[:50], request=request)
        module = get_object_or_404(_public_modules(), code=module_code)
        ctx = {"entitled": entitled_module_codes(request.organization),
               "active": services.active_module_codes(request.organization)}
        return Response(OrganizationModuleSerializer(module, context=ctx).data)


class ModuleActivateView(_ModuleActionView):
    action = "activate"


class ModuleDeactivateView(_ModuleActionView):
    action = "deactivate"
