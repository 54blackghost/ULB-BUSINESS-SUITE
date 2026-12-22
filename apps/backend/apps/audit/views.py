from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.generics import ListAPIView

from apps.access.permissions import OrganizationPermission

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogListView(ListAPIView):
    serializer_class = AuditLogSerializer
    permission_classes = [OrganizationPermission]
    required_permissions = {"GET": "audit.view"}

    @extend_schema(tags=["audit"], parameters=[OpenApiParameter("action", str)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = AuditLog.objects.filter(organization=self.request.organization).select_related("actor")
        action = self.request.query_params.get("action")
        if action:
            qs = qs.filter(action=action[:100])
        return qs
