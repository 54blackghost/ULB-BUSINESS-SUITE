from django.urls import path

from .views import ContactDetailView, ContactListCreateView

org = "organizations/<uuid:organization_id>/"

urlpatterns = [
    path(f"{org}contacts/", ContactListCreateView.as_view(), name="contacts"),
    path(f"{org}contacts/<uuid:contact_id>/", ContactDetailView.as_view(), name="contact-detail"),
]
