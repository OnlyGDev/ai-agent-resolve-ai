"""Durable ticket outbox. One claim per ticket, no blind retries."""
from datetime import timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import SupportTicket, ZohoSyncState
from .zoho import SyncFailure, post_ticket, read_ticket, subject_prefix


def sync_one(config, ticket_id=None):
    now = timezone.now()
    # If the worker died after a POST, we don't know whether it succeeded.
    # Never automatically re-send rows left in that state.
    stale = SupportTicket.objects.filter(zoho_sync_state=ZohoSyncState.SENDING,
                                         zoho_attempted_at__lt=now - timedelta(minutes=2))
    if ticket_id:
        stale = stale.filter(pk=ticket_id)
    stale.update(zoho_sync_state=ZohoSyncState.UNCERTAIN, zoho_error="worker_interrupted")
    with transaction.atomic():
        rows = SupportTicket.objects.select_for_update(skip_locked=True).filter(
            zoho_sync_state=ZohoSyncState.QUEUED,
        )
        if ticket_id:
            rows = rows.filter(pk=ticket_id)
        ticket = rows.order_by("created_at", "id").first()
        if ticket is None:
            return None
        ticket.zoho_sync_state = ZohoSyncState.SENDING
        ticket.zoho_attempted_at = now
        ticket.save(update_fields=["zoho_sync_state", "zoho_attempted_at", "updated_at"])

    # Claim commits before contacting Zoho and no DB lock is held over HTTP.
    pending = SupportTicket.objects.filter(pk=ticket.pk, zoho_sync_state=ZohoSyncState.SENDING,
                                           zoho_attempted_at=now)
    try:
        remote_id, number = post_ticket(config, ticket)
        try:
            with transaction.atomic():
                pending.update(zoho_sync_state=ZohoSyncState.SYNCED, zoho_ticket_id=remote_id,
                               zoho_error="", updated_at=timezone.now())
        except IntegrityError:
            raise SyncFailure("duplicate_remote_id", uncertain=True) from None
        return ticket.reference, ZohoSyncState.SYNCED, number
    except SyncFailure as exc:
        state = ZohoSyncState.UNCERTAIN if exc.uncertain else ZohoSyncState.FAILED
        pending.update(zoho_sync_state=state, zoho_error=exc.code, updated_at=timezone.now())
        return ticket.reference, state, exc.code


def reconcile(config, ticket_id, remote_id):
    ticket = SupportTicket.objects.get(pk=ticket_id, zoho_sync_state=ZohoSyncState.UNCERTAIN)
    remote = read_ticket(config, remote_id)
    if (str(remote.get("id")) != remote_id or str(remote.get("departmentId")) != config.department
            or not str(remote.get("subject", "")).startswith(subject_prefix(ticket))):
        raise SyncFailure("remote_ticket_does_not_match")
    with transaction.atomic():
        updated = SupportTicket.objects.filter(pk=ticket.pk, zoho_sync_state=ZohoSyncState.UNCERTAIN).update(
            zoho_sync_state=ZohoSyncState.SYNCED, zoho_ticket_id=remote_id, zoho_error="", updated_at=timezone.now(),
        )
    if updated != 1:
        raise SyncFailure("ticket_state_changed")
    return ticket.reference
