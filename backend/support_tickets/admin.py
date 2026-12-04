from django.contrib import admin

from core.admin import ReadOnlyRecordAdmin

from .models import SupportTicket


@admin.register(SupportTicket)
class SupportTicketAdmin(ReadOnlyRecordAdmin):
    list_display = ("reference", "subject", "status", "category", "zoho_sync_state", "customer", "updated_at")
    list_select_related = ("customer",)
    list_filter = ("status", "category", "zoho_sync_state")
    search_fields = ("=reference", "subject", "customer__email", "=conversation__id", "=order__id", "=zoho_ticket_id")
    date_hierarchy = "created_at"
    ordering = ("-updated_at", "-id")
    fields = ("id", "reference", "subject", "summary", "status", "category", "customer", "order",
              "conversation", "zoho_sync_state", "zoho_ticket_id", "zoho_attempted_at", "zoho_error", "created_at", "updated_at")
    readonly_fields = fields
