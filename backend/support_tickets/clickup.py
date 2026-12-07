"""A disabled-by-default, one-way Zoho Desk to ClickUp bridge."""
import hashlib
import json
import re
from dataclasses import dataclass
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, build_opener

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from support_chat.issue_context import safe_issue_summary

from .models import ClickUpHandoff, ClickUpPollCheckpoint, HandoffState, SupportTicket, ZohoNoteState, ZohoSyncState
from .zoho import NoRedirect, SyncFailure, access_token, load_config, post_private_clickup_comment, read_ticket, read_ticket_page

CLICKUP_API = "https://api.clickup.com/api/v2"
PAGE_SIZE = 50
MAX_PAGES = 12
OVERLAP = timedelta(minutes=5)
VISIBILITY_LAG = timedelta(minutes=2)


@dataclass(frozen=True)
class Bridge:
    desk: object
    list_id: str
    token: str
    start_at: object

    @property
    def destination(self):
        value = f"{self.desk.org}:{self.desk.department}:{self.list_id}"
        return hashlib.sha256(value.encode()).hexdigest()

    @property
    def stream(self):
        value = f"{self.destination}:{self.start_at.isoformat()}"
        return hashlib.sha256(value.encode()).hexdigest()


def numeric(value, max_chars=64):
    return isinstance(value, str) and re.fullmatch(rf"[0-9]{{1,{max_chars}}}", value) is not None


def moment(value):
    if not isinstance(value, str):
        return None
    try:
        ts = parse_datetime(value)
    except ValueError:
        return None
    return ts if ts is not None and timezone.is_aware(ts) else None


def config():
    if not settings.CLICKUP_ENABLED:
        raise SyncFailure("clickup_disabled")
    start = moment(settings.CLICKUP_ZOHO_START_AT)
    token, list_id = settings.CLICKUP_API_TOKEN.strip(), settings.CLICKUP_LIST_ID.strip()
    if not start or not numeric(list_id) or not token or any(ch.isspace() for ch in token):
        raise SyncFailure("invalid_clickup_configuration")
    return Bridge(load_config(), list_id, token, start)


def safe_desk_url(value, ticket_id):
    if not isinstance(value, str) or len(value) > 400 or any(ch.isspace() or ch == "\\" for ch in value):
        return ""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return ""
    tail = (parsed.fragment or parsed.path).rstrip("/").split("/")[-1]
    if parsed.scheme == "https" and parsed.netloc == "desk.zoho.com" and not parsed.query and tail == ticket_id:
        return value
    return ""


def discover(bridge, *, now=None):
    """Stage a bounded, overlapping scan before moving the checkpoint."""
    now = now or timezone.now()
    through = now - VISIBILITY_LAG
    checkpoint = ClickUpPollCheckpoint.objects.filter(pk=bridge.stream).first()
    cutoff = max(bridge.start_at, checkpoint.checked_through - OVERLAP) if checkpoint else bridge.start_at
    if through < cutoff:
        return 0
    token = access_token(bridge.desk)
    rows_to_queue = {}
    previous = None
    complete = False
    for page in range(MAX_PAGES):
        rows = read_ticket_page(bridge.desk, token, offset=1 + page * PAGE_SIZE, size=PAGE_SIZE)
        for row in rows:
            if not isinstance(row, dict) or not numeric(row.get("id")):
                raise SyncFailure("unexpected_zoho_ticket_record")
            created = moment(row.get("createdTime"))
            if created is None or (previous and created > previous):
                raise SyncFailure("unexpected_zoho_ticket_order")
            previous = created
            if created < cutoff:
                complete = True
                break
            if row.get("departmentId") != bridge.desk.department:
                raise SyncFailure("unexpected_zoho_department")
            if created > through:
                continue
            remote_id = row["id"]
            number = row.get("ticketNumber")
            rows_to_queue[remote_id] = ClickUpHandoff(
                zoho_id=remote_id, zoho_number=number if numeric(number, 24) else "",
                source_created_at=created, destination=bridge.destination, zoho_url=safe_desk_url(row.get("webUrl"), remote_id),
            )
        if complete or len(rows) < PAGE_SIZE:
            complete = True
            break
    if not complete:
        raise SyncFailure("zoho_scan_limit_reached")
    # Unique IDs handle repeated polls. An advancing row lock protects the
    # checkpoint against an older or simultaneous poll stepping it back.
    with transaction.atomic():
        ClickUpHandoff.objects.bulk_create(list(rows_to_queue.values()), ignore_conflicts=True)
        cp, _ = ClickUpPollCheckpoint.objects.select_for_update().get_or_create(
            pk=bridge.stream, defaults={"checked_through": through})
        if through > cp.checked_through:
            cp.checked_through = through
            cp.save(update_fields=["checked_through"])
    return len(rows_to_queue)


def stage_known_ticket(bridge, remote_id):
    """Fast path for one confirmed storefront ticket, not a department scan."""
    if not numeric(remote_id):
        return False
    record = read_ticket(bridge.desk, remote_id)
    if str(record.get("id")) != remote_id or record.get("departmentId") != bridge.desk.department:
        raise SyncFailure("unexpected_zoho_department")
    created = moment(record.get("createdTime"))
    if created is None or created < bridge.start_at:
        return False
    number = record.get("ticketNumber")
    row, _ = ClickUpHandoff.objects.get_or_create(
        zoho_id=remote_id,
        defaults={"zoho_number": number if numeric(number, 24) else "",
                  "source_created_at": created, "destination": bridge.destination,
                  "zoho_url": safe_desk_url(record.get("webUrl"), remote_id)},
    )
    return row.destination == bridge.destination


def task_payload(row):
    number = f"#{row.zoho_number}" if row.zoho_number else row.zoho_id
    details = [
        f"Zoho Desk ticket ID: {row.zoho_id}.",
        "Use the Studio Shop department in Zoho Desk for the customer conversation.",
    ]
    # Use only a linked storefront report that the shopper reviewed and sent to Zoho.
    # Never forward raw subject, summary, contact data or arbitrary URLs.
    # For a missing delivery, use only the short reference of an owned, linked order.
    reviewed = (SupportTicket.objects.filter(zoho_ticket_id=row.zoho_id, zoho_sync_state=ZohoSyncState.SYNCED)
                .values_list("subject", "summary", "order_id", "order__customer_id", "customer_id").first())
    if reviewed:
        subject, report, order_id, order_owner, customer = reviewed
        owned_order_id = order_id if order_owner == customer else None
        details.insert(0, "Issue summary: " + safe_issue_summary(f"{subject} {report}", owned_order_id=owned_order_id))
    if row.zoho_url:
        details.append(f"Zoho ticket: {row.zoho_url}")
    return {"name": f"Studio Shop support {number} [ZD:{row.zoho_id}]",
            "description": "\n".join(details), "notify_all": False}


def post_task(bridge, row):
    request = Request(CLICKUP_API + f"/list/{bridge.list_id}/task",
                      data=json.dumps(task_payload(row)).encode(), headers={
                          "Authorization": bridge.token, "Content-Type": "application/json", "Accept": "application/json",
                      }, method="POST")
    try:
        with build_opener(NoRedirect()).open(request, timeout=10) as response:
            data = json.loads(response.read(128_000))
    except HTTPError as exc:
        raise SyncFailure(f"clickup_http_{exc.code}", uncertain=exc.code not in {400, 401, 403, 404, 422, 429}) from None
    except (URLError, TimeoutError, OSError, ValueError):
        raise SyncFailure("clickup_result_unknown", uncertain=True) from None
    task_id = data.get("id") if isinstance(data, dict) else None
    if not isinstance(task_id, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", task_id):
        raise SyncFailure("clickup_missing_task_id", uncertain=True)
    return task_id, "https://app.clickup.com/t/" + task_id


def deliver_one(bridge, *, zoho_id=None):
    with transaction.atomic():
        candidates = ClickUpHandoff.objects.select_for_update().filter(
            state=HandoffState.QUEUED, destination=bridge.destination)
        if zoho_id is not None:
            candidates = candidates.filter(zoho_id=zoho_id)
        row = candidates.order_by("source_created_at", "zoho_id").first()
        if not row:
            return None
        row.state = HandoffState.SENDING
        row.save(update_fields=["state", "updated_at"])
    # Never repeat creating a task when the result of the first request is unknown.
    try:
        row.clickup_task_id, row.clickup_task_url = post_task(bridge, row)
        row.state = HandoffState.COMPLETE
        row.zoho_note_state = ZohoNoteState.SENDING
    except SyncFailure as exc:
        row.state = HandoffState.UNCERTAIN if exc.uncertain else HandoffState.FAILED
        row.error = exc.code
    row.save(update_fields=["state", "clickup_task_id", "clickup_task_url", "error", "zoho_note_state", "updated_at"])
    # Task delivery is final before the separate note request. Never recreate
    # the task or retry a comment after a crash or an ambiguous provider result.
    if row.state == HandoffState.COMPLETE:
        try:
            row.zoho_comment_id = post_private_clickup_comment(bridge.desk, row.zoho_id, row.clickup_task_id)
            row.zoho_note_state = ZohoNoteState.COMPLETE
        except SyncFailure as exc:
            row.zoho_note_state = ZohoNoteState.UNCERTAIN if exc.uncertain else ZohoNoteState.FAILED
            row.zoho_note_error = exc.code
        row.save(update_fields=["zoho_comment_id", "zoho_note_state", "zoho_note_error", "updated_at"])
    return row.state
