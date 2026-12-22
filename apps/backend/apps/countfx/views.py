"""
API CountFX. Toutes les routes exigent le module `countfx` utilisable par l'organisation.
La comptabilité est commune à l'organisation (pas de filtrage par responsable).
"""

from datetime import date as date_type

from django.db.models import Q
from django.http import HttpResponse
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.access.permissions import OrganizationPermission
from apps.audit.services import record
from common.exceptions import DomainError

from . import reports, services
from .models import Entry, Journal, UnpostedEvent
from .serializers import (
    AccountCreateSerializer,
    AccountSerializer,
    AccountUpdateSerializer,
    EntryCreateSerializer,
    EntrySerializer,
    EntrySummarySerializer,
    EntryUpdateSerializer,
    ExpenseSerializer,
    JournalSerializer,
    ReverseSerializer,
    SettingsSerializer,
    SettingsWriteSerializer,
    UnpostedEventSerializer,
)

TAG = ["countfx"]
MAX_PERIOD_DAYS = 3660  # 10 ans : borne les calculs et extractions


class CountFXView(APIView):
    permission_classes = [OrganizationPermission]
    required_module = "countfx"


class CountFXListView(ListAPIView):
    permission_classes = [OrganizationPermission]
    required_module = "countfx"


def _period(request) -> tuple[date_type, date_type]:
    """Période ?from=AAAA-MM-JJ&to=AAAA-MM-JJ, par défaut exercice en cours jusqu'à aujourd'hui."""
    default_from, default_to = reports.default_period(request.organization)
    try:
        date_from = date_type.fromisoformat(request.query_params["from"]) if request.query_params.get("from") \
            else default_from
        date_to = date_type.fromisoformat(request.query_params["to"]) if request.query_params.get("to") \
            else default_to
    except ValueError as exc:
        raise DomainError("Dates attendues au format AAAA-MM-JJ.", code="invalid_dates") from exc
    if date_from > date_to or (date_to - date_from).days > MAX_PERIOD_DAYS:
        raise DomainError("Période invalide.", code="invalid_dates")
    return date_from, date_to


PERIOD_PARAMS = [OpenApiParameter("from", str), OpenApiParameter("to", str)]


def _detail(organization, entry_id, code=status.HTTP_200_OK) -> Response:
    return Response(EntrySerializer(services.get_entry(organization, entry_id)).data, status=code)


# ------------------------------------------------------------------ Paramètres, plan comptable, journaux
class SettingsView(CountFXView):
    required_permissions = {"GET": "countfx.view", "PATCH": "countfx.settings"}

    @extend_schema(responses=SettingsSerializer, tags=TAG)
    def get(self, request, organization_id):
        return Response(SettingsSerializer(services.get_settings(request.organization)).data)

    @extend_schema(request=SettingsWriteSerializer, responses=SettingsSerializer, tags=TAG)
    def patch(self, request, organization_id):
        s = SettingsWriteSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(SettingsSerializer(services.update_settings(request.membership, s.validated_data,
                                                                    request=request)).data)


class AccountListCreateView(CountFXListView):
    serializer_class = AccountSerializer
    pagination_class = None  # plan comptable : liste complète (quelques centaines de comptes au plus)
    required_permissions = {"GET": "countfx.view", "POST": "countfx.settings"}

    @extend_schema(tags=TAG, parameters=[OpenApiParameter("q", str), OpenApiParameter("class", str),
                                         OpenApiParameter("active", bool)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        p = self.request.query_params
        return services.search_accounts(self.request.organization, q=p.get("q", ""),
                                        account_class=p.get("class", ""), active_only=p.get("active") == "true")[:1000]

    @extend_schema(request=AccountCreateSerializer, responses={201: AccountSerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = AccountCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        account = services.create_account(request.membership, s.validated_data, request=request)
        return Response(AccountSerializer(account).data, status=status.HTTP_201_CREATED)


class AccountDetailView(CountFXView):
    required_permissions = {"PATCH": "countfx.settings"}

    @extend_schema(request=AccountUpdateSerializer, responses=AccountSerializer, tags=TAG)
    def patch(self, request, organization_id, account_id):
        account = services.get_account(request.organization, account_id)
        s = AccountUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        return Response(AccountSerializer(services.update_account(request.membership, account, s.validated_data,
                                                                  request=request)).data)


class JournalListView(CountFXView):
    required_permissions = {"GET": "countfx.view"}

    @extend_schema(responses=JournalSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        services.ensure_setup(request.organization)
        qs = Journal.objects.filter(organization=request.organization).select_related("treasury_account")
        return Response(JournalSerializer(qs, many=True).data)


# ------------------------------------------------------------------ Écritures
class EntryListCreateView(CountFXListView):
    serializer_class = EntrySummarySerializer
    required_permissions = {"GET": "countfx.view", "POST": "countfx.manage"}

    @extend_schema(tags=TAG, parameters=PERIOD_PARAMS + [OpenApiParameter(p, str) for p in
                                                         ("journal", "status", "source", "q")])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        qs = services.entries(self.request.organization)
        p = self.request.query_params
        if p.get("journal"):
            qs = qs.filter(journal__code=p["journal"][:5].upper())
        if p.get("status") in Entry.Status.values:
            qs = qs.filter(status=p["status"])
        if p.get("source") in Entry.Source.values:
            qs = qs.filter(source=p["source"])
        if p.get("from") or p.get("to"):
            date_from, date_to = _period(self.request)
            qs = qs.filter(date__gte=date_from, date__lte=date_to)
        q = p.get("q", "").strip()[:100]
        if q:
            qs = qs.filter(Q(label__icontains=q) | Q(number__icontains=q) | Q(reference__icontains=q))
        return qs

    @extend_schema(request=EntryCreateSerializer, responses={201: EntrySerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = EntryCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        entry = services.create_entry(request.membership, s.validated_data)
        return _detail(request.organization, entry.id, status.HTTP_201_CREATED)


class EntryDetailView(CountFXView):
    required_permissions = {"GET": "countfx.view", "PATCH": "countfx.manage", "DELETE": "countfx.manage"}

    @extend_schema(responses=EntrySerializer, tags=TAG)
    def get(self, request, organization_id, entry_id):
        return _detail(request.organization, entry_id)

    @extend_schema(request=EntryUpdateSerializer, responses=EntrySerializer, tags=TAG)
    def patch(self, request, organization_id, entry_id):
        s = EntryUpdateSerializer(data=request.data, partial=True)
        s.is_valid(raise_exception=True)
        entry = services.get_entry(request.organization, entry_id, lock=True)
        services.update_entry(request.membership, entry, s.validated_data)
        return _detail(request.organization, entry_id)

    @extend_schema(responses={204: None}, tags=TAG)
    def delete(self, request, organization_id, entry_id):
        services.delete_entry(request.membership, services.get_entry(request.organization, entry_id, lock=True))
        return Response(status=status.HTTP_204_NO_CONTENT)


class EntryPostView(CountFXView):
    required_permissions = {"POST": "countfx.manage"}

    @extend_schema(request=None, responses=EntrySerializer, tags=TAG)
    def post(self, request, organization_id, entry_id):
        entry = services.get_entry(request.organization, entry_id, lock=True)
        services.post_entry(request.membership, entry, request=request)
        return _detail(request.organization, entry_id)


class EntryReverseView(CountFXView):
    """Contre-passe une écriture validée et renvoie l'EXTOURNE créée."""

    required_permissions = {"POST": "countfx.reverse"}

    @extend_schema(request=ReverseSerializer, responses={201: EntrySerializer}, tags=TAG)
    def post(self, request, organization_id, entry_id):
        s = ReverseSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        entry = services.get_entry(request.organization, entry_id, lock=True)
        reversal = services.reverse_entry(request.membership, entry, s.validated_data["date"], request=request)
        return _detail(request.organization, reversal.id, status.HTTP_201_CREATED)


class ExpenseView(CountFXView):
    required_permissions = {"POST": "countfx.manage"}

    @extend_schema(request=ExpenseSerializer, responses={201: EntrySerializer}, tags=TAG)
    def post(self, request, organization_id):
        s = ExpenseSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        entry = services.record_expense(request.membership, s.validated_data, request=request)
        return _detail(request.organization, entry.id, status.HTTP_201_CREATED)


# ------------------------------------------------------------------ Automatismes BillFX
class UnpostedListView(CountFXView):
    required_permissions = {"GET": "countfx.view"}

    @extend_schema(responses=UnpostedEventSerializer(many=True), tags=TAG)
    def get(self, request, organization_id):
        qs = UnpostedEvent.objects.filter(organization=request.organization, resolved_at__isnull=True)[:200]
        return Response(UnpostedEventSerializer(qs, many=True).data)


class UnpostedResolveView(CountFXView):
    required_permissions = {"POST": "countfx.manage"}

    @extend_schema(request=None, responses={204: None}, tags=TAG)
    def post(self, request, organization_id, unposted_id):
        services.resolve_unposted(request.membership, unposted_id)
        return Response(status=status.HTTP_204_NO_CONTENT)


class BillFXSyncView(CountFXView):
    """Rattrape les factures, avoirs et paiements BillFX non encore comptabilisés (idempotent)."""

    required_permissions = {"POST": "countfx.manage"}
    throttle_scope = "countfx_sync"

    @extend_schema(request=None, responses={200: dict}, tags=TAG)
    def post(self, request, organization_id):
        counts = services.import_billfx_history(request.organization)
        record("countfx.billfx_synced", actor=request.user, organization=request.organization,
               resource_type="countfx", metadata=counts, request=request)
        return Response(counts)


# ------------------------------------------------------------------ États
class DashboardView(CountFXView):
    required_permissions = {"GET": "countfx.view"}

    @extend_schema(responses={200: dict}, tags=TAG)
    def get(self, request, organization_id):
        return Response(reports.dashboard(request.organization))


class TrialBalanceView(CountFXView):
    required_permissions = {"GET": "countfx.view"}

    @extend_schema(responses={200: dict}, tags=TAG, parameters=PERIOD_PARAMS)
    def get(self, request, organization_id):
        return Response(reports.trial_balance(request.organization, *_period(request)))


class LedgerView(CountFXView):
    required_permissions = {"GET": "countfx.view"}

    @extend_schema(responses={200: dict}, tags=TAG, parameters=PERIOD_PARAMS)
    def get(self, request, organization_id, account_id):
        account = services.get_account(request.organization, account_id)
        return Response(reports.ledger(request.organization, account, *_period(request)))


class IncomeStatementView(CountFXView):
    required_permissions = {"GET": "countfx.view"}

    @extend_schema(responses={200: dict}, tags=TAG, parameters=PERIOD_PARAMS)
    def get(self, request, organization_id):
        return Response(reports.income_statement(request.organization, *_period(request)))


class ExportView(CountFXView):
    """Export CSV des écritures validées. Action auditée (extraction de données financières)."""

    required_permissions = {"GET": "countfx.export"}
    throttle_scope = "countfx_export"

    @extend_schema(responses={(200, "text/csv"): str}, tags=TAG, parameters=PERIOD_PARAMS)
    def get(self, request, organization_id):
        date_from, date_to = _period(request)
        content = reports.export_entries_csv(request.organization, date_from, date_to)
        record("countfx.exported", actor=request.user, organization=request.organization, resource_type="countfx",
               metadata={"from": str(date_from), "to": str(date_to)}, request=request)
        response = HttpResponse("\ufeff" + content, content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="ecritures_{date_from:%Y%m%d}_{date_to:%Y%m%d}.csv"'
        return response
