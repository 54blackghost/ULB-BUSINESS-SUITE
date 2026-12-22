from django.contrib import admin

from .models import OutboxEvent, ProcessedWebhook


@admin.register(OutboxEvent)
class OutboxEventAdmin(admin.ModelAdmin):
    list_display = ["event_type", "status", "attempts", "created_at", "processed_at"]
    list_filter = ["status", "event_type"]
    readonly_fields = [f.name for f in OutboxEvent._meta.fields]


@admin.register(ProcessedWebhook)
class ProcessedWebhookAdmin(admin.ModelAdmin):
    list_display = ["provider", "event_id", "event_type", "received_at"]
    readonly_fields = [f.name for f in ProcessedWebhook._meta.fields]
