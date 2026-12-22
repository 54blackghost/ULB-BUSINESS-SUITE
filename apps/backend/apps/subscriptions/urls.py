from django.urls import path

from . import views

org = "organizations/<uuid:organization_id>/subscription/"

urlpatterns = [
    path("plans/", views.PlanListView.as_view(), name="plans"),
    path("plans/<slug:plan_code>/", views.PlanDetailView.as_view(), name="plan-detail"),
    path(org, views.SubscriptionView.as_view(), name="subscription"),
    path(f"{org}checkout/", views.CheckoutView.as_view(), name="subscription-checkout"),
    path(f"{org}cancel/", views.CancelView.as_view(), name="subscription-cancel"),
    path(f"{org}invoices/", views.InvoiceListView.as_view(), name="subscription-invoices"),
]
