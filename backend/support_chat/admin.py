from django.contrib import admin

from core.admin import ReadOnlyRecordAdmin

from .models import ChatConversation, ChatMessage


@admin.register(ChatConversation)
class ChatConversationAdmin(ReadOnlyRecordAdmin):
    list_display = ("id", "customer", "order", "feedback_state", "rating", "updated_at")
    list_filter = ("feedback_state", "rating")
    list_select_related = ("customer", "order")
    search_fields = ("=id", "customer__email", "=order__id")
    date_hierarchy = "created_at"
    ordering = ("-updated_at", "-id")
    fields = ("id", "customer", "order", "feedback_state", "rating", "closed_at", "created_at", "updated_at")
    readonly_fields = fields


@admin.register(ChatMessage)
class ChatMessageAdmin(ReadOnlyRecordAdmin):
    list_display = ("conversation_id", "sequence", "role", "generation_state", "created_at")
    list_filter = ("role", "generation_state")
    search_fields = ("=id", "=conversation__id", "conversation__customer__email")
    date_hierarchy = "created_at"
    ordering = ("-created_at", "-id")
    fields = ("id", "conversation", "sequence", "role", "text", "reply_to", "generation_state", "created_at", "updated_at")
    readonly_fields = fields
