from django.contrib import admin

from .models import Account, Entry, Journal


@admin.register(Entry)
class EntryAdmin(admin.ModelAdmin):
    list_display = ["number", "journal", "organization", "date", "label", "total", "status"]
    list_filter = ["status", "source"]
    search_fields = ["number", "label"]

    def has_change_permission(self, request, obj=None):
        # Une écriture validée est immuable, y compris depuis l'admin Django.
        return obj is None or obj.status == Entry.Status.DRAFT

    def has_delete_permission(self, request, obj=None):
        return obj is None or obj.status == Entry.Status.DRAFT


admin.site.register(Account)
admin.site.register(Journal)
