from django.urls import path

from . import views

base = "organizations/<uuid:organization_id>/billfx/"
doc = f"{base}documents/<uuid:document_id>/"

urlpatterns = [
    path(f"{base}stats/", views.StatsView.as_view(), name="billfx-stats"),
    path(f"{base}members/", views.AssignableMembersView.as_view(), name="billfx-members"),
    path(f"{base}settings/", views.SettingsView.as_view(), name="billfx-settings"),
    path(f"{base}products/", views.ProductListCreateView.as_view(), name="billfx-products"),
    path(f"{base}products/<uuid:product_id>/", views.ProductDetailView.as_view(), name="billfx-product"),
    path(f"{base}documents/", views.DocumentListCreateView.as_view(), name="billfx-documents"),
    path(doc, views.DocumentDetailView.as_view(), name="billfx-document"),
    path(f"{doc}send/", views.QuoteSendView.as_view(), name="billfx-quote-send"),
    path(f"{doc}accept/", views.QuoteAcceptView.as_view(), name="billfx-quote-accept"),
    path(f"{doc}decline/", views.QuoteDeclineView.as_view(), name="billfx-quote-decline"),
    path(f"{doc}convert/", views.QuoteConvertView.as_view(), name="billfx-quote-convert"),
    path(f"{doc}duplicate/", views.DuplicateView.as_view(), name="billfx-duplicate"),
    path(f"{doc}issue/", views.InvoiceIssueView.as_view(), name="billfx-invoice-issue"),
    path(f"{doc}cancel/", views.InvoiceCancelView.as_view(), name="billfx-invoice-cancel"),
    path(f"{doc}payments/", views.DocumentPaymentsView.as_view(), name="billfx-document-payments"),
    path(f"{base}payments/", views.PaymentListView.as_view(), name="billfx-payments"),
    path(f"{base}payments/<uuid:payment_id>/void/", views.PaymentVoidView.as_view(), name="billfx-payment-void"),
]
