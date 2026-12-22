from django.contrib import admin

from .models import PlatformStaff


@admin.register(PlatformStaff)
class PlatformStaffAdmin(admin.ModelAdmin):
    """Lecture seule : les accès se gèrent depuis la console (traçabilité + anti-escalade)."""

    list_display = ["user", "role", "is_active", "granted_by", "created_at", "revoked_at"]
    list_filter = ["role", "is_active"]
    search_fields = ["user__email"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
