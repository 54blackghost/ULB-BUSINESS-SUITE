from django.urls import path

from .views import ClerkWebhookView, MeView, MfaConfirmView

urlpatterns = [
    path("me/", MeView.as_view(), name="me"),
    path("me/mfa/confirm/", MfaConfirmView.as_view(), name="me-mfa-confirm"),
    path("webhooks/clerk/", ClerkWebhookView.as_view(), name="webhook-clerk"),
]
