from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .models import Permission, Role
from .permissions import OrganizationPermission
from .serializers import PermissionSerializer, RoleSerializer, RoleWriteSerializer


class PermissionListView(APIView):
    """Catalogue global des permissions (référentiel, non sensible)."""

    @extend_schema(responses=PermissionSerializer(many=True), tags=["roles"])
    def get(self, request):
        return Response(PermissionSerializer(Permission.objects.all(), many=True).data)


class RoleListCreateView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "roles.view", "POST": "roles.manage"}

    @extend_schema(responses=RoleSerializer(many=True), tags=["roles"])
    def get(self, request, organization_id):
        roles = services.roles_for_organization(request.organization)
        return Response(RoleSerializer(roles, many=True).data)

    @extend_schema(request=RoleWriteSerializer, responses={201: RoleSerializer}, tags=["roles"])
    def post(self, request, organization_id):
        serializer = RoleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = services.create_custom_role(request.membership, request=request, **serializer.validated_data)
        return Response(RoleSerializer(role).data, status=status.HTTP_201_CREATED)


class RoleDetailView(APIView):
    permission_classes = [OrganizationPermission]
    required_permissions = {"PATCH": "roles.manage", "DELETE": "roles.manage"}

    def _get_role(self, request, role_id) -> Role:
        # Filtre par organisation : le rôle d'une autre organisation est introuvable.
        return get_object_or_404(Role, id=role_id, organization=request.organization)

    @extend_schema(request=RoleWriteSerializer, responses=RoleSerializer, tags=["roles"])
    def patch(self, request, organization_id, role_id):
        role = self._get_role(request, role_id)
        serializer = RoleWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        role = services.update_custom_role(request.membership, role, request=request, **serializer.validated_data)
        return Response(RoleSerializer(role).data)

    @extend_schema(responses={204: None}, tags=["roles"])
    def delete(self, request, organization_id, role_id):
        services.delete_custom_role(request.membership, self._get_role(request, role_id), request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
