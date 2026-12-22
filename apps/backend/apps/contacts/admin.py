from django.contrib import admin

from .models import Contact


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ["__str__", "organization", "email", "phone", "source", "is_archived", "created_at"]
    list_filter = ["source", "is_archived"]
    search_fields = ["first_name", "last_name", "company_name", "email", "phone"]
