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


@app.task(bind=True, name="support_tickets.deliver_clickup_resolution", ignore_result=True,
          acks_late=True, max_retries=22)
def deliver_clickup_resolution(self, task_id):
    from . import resolution
    from .models import ClickUpHandoff, HandoffState, ResolutionState

    if not settings.CLICKUP_RESOLUTION_WEBHOOK_ENABLED or not settings.SUPPORT_TICKET_CELERY_ENABLED:
        return
    try:
        config = resolution.load_config()
    except zoho.SyncFailure:
        return
    if not config.allows_task(task_id):
        return
    scope = ClickUpHandoff.objects.filter(
        destination=config.bridge.destination, state=HandoffState.COMPLETE, clickup_task_id=task_id,
        source_created_at__gte=config.start_at,
    )
    if not scope.filter(resolution_state__in=(ResolutionState.WAITING, ResolutionState.REPLY_PENDING)).exists():
        return
    resolution.run_once(config, task_id, bypass_initial_interval=self.request.retries == 0)
    state = scope.values("resolution_state", "resolution_error").first()
    # Follow an accepted but pending email by reading the existing thread. A
    # safe provider read may also be retried; uncertain writes are never retried.
    if state and (state["resolution_state"] == ResolutionState.REPLY_PENDING
                  or (state["resolution_state"] == ResolutionState.WAITING and state["resolution_error"])):
        if self.request.retries < self.max_retries:
            raise self.retry(countdown=35)
