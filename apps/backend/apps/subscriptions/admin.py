from django.contrib import admin

from .models import Payment, Plan, PlanModule, Subscription, SubscriptionInvoice


class PlanModuleInline(admin.TabularInline):
    model = PlanModule
    extra = 0


@admin.register(Plan)
class PlanAdmin(admin.ModelAdmin):
    list_display = ["code", "name", "price", "currency", "billing_interval", "is_active", "is_public"]
    inlines = [PlanModuleInline]


@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ["organization", "plan", "status", "current_period_end"]
    list_filter = ["status", "plan"]


admin.site.register(SubscriptionInvoice)
admin.site.register(Payment)
