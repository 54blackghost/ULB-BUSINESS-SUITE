from django.contrib import admin

from .models import Conversation, Message


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = ["__str__", "organization", "channel", "status", "assigned_to", "last_message_at"]
    list_filter = ["channel", "status"]


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ["conversation", "direction", "created_at"]
    readonly_fields = [f.name for f in Message._meta.fields]
