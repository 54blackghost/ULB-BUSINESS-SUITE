from django.contrib import admin

from .models import BillingSettings, Document, Payment, Product


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ["number", "kind", "organization", "status", "total", "currency", "issue_date"]
    list_filter = ["kind", "status"]
    search_fields = ["number"]

    def has_change_permission(self, request, obj=None):
        # Une facture émise est immuable, y compris depuis l'admin Django.
        return obj is None or obj.status == Document.Status.DRAFT

    def has_delete_permission(self, request, obj=None):
        return obj is None or obj.status == Document.Status.DRAFT


admin.site.register(Product)
admin.site.register(BillingSettings)
admin.site.register(Payment)
