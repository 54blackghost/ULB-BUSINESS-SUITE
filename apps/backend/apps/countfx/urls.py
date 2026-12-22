from django.urls import path

from . import views

base = "organizations/<uuid:organization_id>/countfx/"
entry = f"{base}entries/<uuid:entry_id>/"

urlpatterns = [
    path(f"{base}dashboard/", views.DashboardView.as_view(), name="countfx-dashboard"),
    path(f"{base}settings/", views.SettingsView.as_view(), name="countfx-settings"),
    path(f"{base}accounts/", views.AccountListCreateView.as_view(), name="countfx-accounts"),
    path(f"{base}accounts/<uuid:account_id>/", views.AccountDetailView.as_view(), name="countfx-account"),
    path(f"{base}accounts/<uuid:account_id>/ledger/", views.LedgerView.as_view(), name="countfx-ledger"),
    path(f"{base}journals/", views.JournalListView.as_view(), name="countfx-journals"),
    path(f"{base}entries/", views.EntryListCreateView.as_view(), name="countfx-entries"),
    path(entry, views.EntryDetailView.as_view(), name="countfx-entry"),
    path(f"{entry}post/", views.EntryPostView.as_view(), name="countfx-entry-post"),
    path(f"{entry}reverse/", views.EntryReverseView.as_view(), name="countfx-entry-reverse"),
    path(f"{base}expenses/", views.ExpenseView.as_view(), name="countfx-expenses"),
    path(f"{base}unposted/", views.UnpostedListView.as_view(), name="countfx-unposted"),
    path(f"{base}unposted/<uuid:unposted_id>/resolve/", views.UnpostedResolveView.as_view(),
         name="countfx-unposted-resolve"),
    path(f"{base}sync/billfx/", views.BillFXSyncView.as_view(), name="countfx-sync-billfx"),
    path(f"{base}reports/trial-balance/", views.TrialBalanceView.as_view(), name="countfx-trial-balance"),
    path(f"{base}reports/income-statement/", views.IncomeStatementView.as_view(), name="countfx-income-statement"),
    path(f"{base}exports/entries.csv", views.ExportView.as_view(), name="countfx-export"),
]
