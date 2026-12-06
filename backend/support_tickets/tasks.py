"""Send a single reviewed ticket to Zoho, then hand off to ClickUp."""
from uuid import UUID

from django.conf import settings

from config.celery import app
from . import clickup, zoho
from .models import SupportTicket, ZohoSyncState
from .sync import sync_one


@app.task(name="support_tickets.deliver_reviewed_ticket", ignore_result=True, acks_late=True)
def deliver_reviewed_ticket(ticket_id):
    if not settings.SUPPORT_TICKET_CELERY_ENABLED or not settings.ZOHO_DESK_ENABLED:
        return
    try:
        target = UUID(str(ticket_id))
    except ValueError:
        return
    ticket = SupportTicket.objects.filter(pk=target).only("zoho_sync_state", "zoho_ticket_id").first()
    if not ticket or ticket.zoho_sync_state not in {ZohoSyncState.QUEUED, ZohoSyncState.SYNCED}:
        return

    if ticket.zoho_sync_state == ZohoSyncState.QUEUED:
        sync_one(zoho.load_config(), ticket_id=target)
        ticket.refresh_from_db(fields=["zoho_sync_state", "zoho_ticket_id"])
    if ticket.zoho_sync_state != ZohoSyncState.SYNCED or not settings.CLICKUP_ENABLED:
        return

    # No blind retries for provider writes. If the read or handoff is delayed,
    # the existing Zoho poller remains the backup for this same Zoho ID.
    if ticket.zoho_ticket_id:
        bridge = clickup.config()
        if clickup.stage_known_ticket(bridge, ticket.zoho_ticket_id):
            clickup.deliver_one(bridge, zoho_id=ticket.zoho_ticket_id)
