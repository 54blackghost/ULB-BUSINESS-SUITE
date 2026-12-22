from django.contrib import admin

from .models import FollowUp, Lead, PipelineStage


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ["title", "organization", "status", "value", "currency", "owner", "updated_at"]
    list_filter = ["status", "source"]
    search_fields = ["title"]


admin.site.register(PipelineStage)
admin.site.register(FollowUp)
