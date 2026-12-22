from django.contrib import admin

from .models import User


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ["email", "clerk_user_id", "is_active", "is_staff", "created_at"]
    search_fields = ["email", "clerk_user_id", "first_name", "last_name"]
    list_filter = ["is_active", "is_staff"]
    readonly_fields = ["id", "clerk_user_id", "clerk_updated_at", "created_at", "updated_at", "password", "last_login"]
    exclude = ["user_permissions", "groups"]
