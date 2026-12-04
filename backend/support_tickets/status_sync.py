"""Read Zoho status for existing links without changing anything in Desk."""
from time import monotonic

from django.utils import timezone

from .models import SupportTicket, TicketStatus, ZohoSyncState
from .zoho import SyncFailure, access_token, read_ticket


def desk_status(remote):
    """Map Desk's configured status and broad category, preserving unknowns."""
    def normalized(key):
        value = remote.get(key)
        return " ".join(value.split()).casefold() if isinstance(value, str) else ""

    label, kind = normalized("status"), normalized("statusType")
    if label == "resolved":
        return TicketStatus.RESOLVED
    if kind == "closed" or label == "closed":
        return TicketStatus.CLOSED
    if kind == "on hold" or label in {"on hold", "in progress", "escalated"}:
        return TicketStatus.IN_PROGRESS
    if kind == "open" or label in {"open", "pending", "reopened"}:
        return TicketStatus.OPEN
    return None


class StatusPoller:
    def __init__(self, config):
        self.config = config
        self.cursor = None
        self.token = None
        self.token_until = 0

    def poll_one(self):
        # Rotate over every linked ticket, even closed ones, so reopening
        # in Desk makes a ticket reappear without creating a new ticket.
        linked = SupportTicket.objects.filter(zoho_sync_state=ZohoSyncState.SYNCED,
                                               zoho_ticket_id__isnull=False).order_by("pk")
        fields = ("id", "reference", "status", "zoho_ticket_id")
        candidates = linked if self.cursor is None else linked.filter(pk__gt=self.cursor)
        ticket = candidates.only(*fields).first()
        if ticket is None and self.cursor is not None:
            ticket = linked.only(*fields).first()
        if ticket is None:
            return None
        self.cursor = ticket.pk
        if self.token is None or monotonic() >= self.token_until:
            self.token = access_token(self.config)
            self.token_until = monotonic() + 20 * 60
        try:
            remote = read_ticket(self.config, ticket.zoho_ticket_id, token=self.token)
        except SyncFailure as exc:
            if exc.code == "read_http_401":
                self.token = None
            raise
        if (str(remote.get("id")) != ticket.zoho_ticket_id
                or str(remote.get("departmentId")) != self.config.department):
            raise SyncFailure("remote_ticket_does_not_match")
        status = desk_status(remote)
        if status is None or status == ticket.status:
            return None
        # Keep the send/reconcile state independent. Guard against changing a
        # link or status that was edited while the external GET was in flight.
        if linked.filter(pk=ticket.pk, zoho_ticket_id=ticket.zoho_ticket_id, status=ticket.status).update(
            status=status, updated_at=timezone.now(),
        ):
            return ticket.reference, status
        return None
