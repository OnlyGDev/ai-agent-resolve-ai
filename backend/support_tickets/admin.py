from django.contrib import admin

from core.admin import ReadOnlyRecordAdmin

from .models import ClickUpHandoff, SupportTicket


@admin.register(SupportTicket)
class SupportTicketAdmin(ReadOnlyRecordAdmin):
    list_display = ("reference", "subject", "status", "category", "zoho_sync_state", "customer", "guest_email", "updated_at")
    list_select_related = ("customer",)
    list_filter = ("status", "category", "zoho_sync_state")
    search_fields = ("=reference", "subject", "customer__email", "guest_email", "=conversation__id", "=order__id", "=zoho_ticket_id")
    date_hierarchy = "created_at"
    ordering = ("-updated_at", "-id")
    fields = ("id", "reference", "subject", "summary", "status", "category", "customer", "order",
              "conversation", "guest_email", "guest_conversation", "zoho_sync_state", "zoho_ticket_id", "zoho_attempted_at", "zoho_error", "created_at", "updated_at")
    readonly_fields = fields


@admin.register(ClickUpHandoff)
class ClickUpHandoffAdmin(ReadOnlyRecordAdmin):
    list_display = ("zoho_id", "zoho_number", "state", "clickup_task_id", "zoho_note_state", "resolution_state", "updated_at")
    list_filter = ("state", "zoho_note_state", "resolution_state")
    search_fields = ("=zoho_id", "=zoho_number", "=clickup_task_id")
    fields = ("zoho_id", "zoho_number", "zoho_url", "source_created_at",
              "state", "clickup_task_id", "clickup_task_url", "error", "zoho_note_state", "zoho_comment_id",
              "zoho_note_error", "resolution_state", "resolution_checked_at",
              "resolution_attempted_at", "resolution_thread_id", "resolution_error", "updated_at")
    readonly_fields = fields
