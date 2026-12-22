from django.contrib import admin

from .models import Module, OrganizationModule


@admin.register(Module)
class ModuleAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "status", "is_public", "version", "sort_order"]
    list_filter = ["status", "is_public"]


@admin.register(OrganizationModule)
class OrganizationModuleAdmin(admin.ModelAdmin):
    list_display = ["organization", "module", "status", "activated_at"]
    list_filter = ["status", "module"]
