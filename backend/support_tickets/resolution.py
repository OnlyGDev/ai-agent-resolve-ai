"""Send a resolution email before mirroring one configured ClickUp closure."""
from dataclasses import dataclass
from datetime import timedelta
import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from . import clickup, zoho
from .models import ClickUpHandoff, HandoffState, ResolutionState, SupportTicket, TicketStatus
from .zoho import SyncFailure

CHECK_INTERVAL = timedelta(seconds=30)
REPLY_TIMEOUT = timedelta(minutes=10)
REPLY_TEXT = ("Hi,\n\nYour Studio Shop support ticket has been resolved. Please try again when you have a moment. "
              "If you're still seeing the issue, reply to this email and we'll take another look.\n\n"
              "Thanks,\nStudio Shop Support")


@dataclass(frozen=True)
class ResolutionConfig:
    bridge: clickup.Bridge
    start_at: object
    status: str
    closed_status: str
    sender: str
    only_recipient: str = ""
    only_task_id: str = ""

    def allows_task(self, task_id):
        return not self.only_task_id or task_id == self.only_task_id


def load_config():
    if not settings.RESOLUTION_SYNC_ENABLED or not settings.ZOHO_DESK_ENABLED:
        raise SyncFailure("resolution_sync_disabled")
    started = clickup.moment(settings.RESOLUTION_START_AT)
    status = settings.CLICKUP_RESOLVED_STATUS.strip().casefold()
    closed = settings.ZOHO_RESOLUTION_CLOSED_STATUS.strip()
    sender = email_address(settings.ZOHO_RESOLUTION_FROM_EMAIL.strip())
    only = settings.RESOLUTION_ONLY_RECIPIENT.strip()
    task_id = settings.RESOLUTION_ONLY_TASK_ID.strip()
    if (not started or not status or not closed or not sender or len(status) > 100 or len(closed) > 120
            or (only and not email_address(only))
            or (task_id and (not only or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", task_id)))):
        raise SyncFailure("invalid_resolution_configuration")
    return ResolutionConfig(clickup.config(), started, status, closed, sender, only, task_id)


def fetch_task(bridge, task_id):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", task_id):
        raise SyncFailure("invalid_clickup_task_id")
    req = Request(clickup.CLICKUP_API + "/task/" + task_id,
                  headers={"Authorization": bridge.token, "Accept": "application/json"})
    try:
        with build_opener(zoho.NoRedirect()).open(req, timeout=8) as response:
            result = json.loads(response.read(256_000))
    except HTTPError as exc:
        raise SyncFailure(f"resolution_clickup_http_{exc.code}") from None
    except (URLError, OSError, ValueError):
        raise SyncFailure("resolution_clickup_read_failed") from None
    if not isinstance(result, dict):
        raise SyncFailure("resolution_clickup_invalid_task")
    return result


def email_address(value):
    if not isinstance(value, str) or not value or len(value) > 254 or re.search(r"[\r\n,;<>]", value):
        return ""
    try:
        validate_email(value)
    except ValidationError:
        return ""
    host = value.rsplit("@", 1)[-1].casefold()
    return "" if host == "localhost" or host.endswith((".test", ".invalid", ".localhost")) else value


def matching_thread(result, thread_id, recipient):
    return (result.get("id") == thread_id and result.get("channel") == "EMAIL"
            and result.get("direction") == "out" and result.get("visibility") == "public"
            and result.get("isForward") is not True
            and str(result.get("to", "")).strip().casefold() == recipient.casefold())


def send_resolution(config, token, ticket_id, recipient, sender):
    if not clickup.numeric(ticket_id):
        raise SyncFailure("invalid_zoho_id")
    req = Request(zoho.DESK_ROOT + "/tickets/" + ticket_id + "/sendReply?sendImmediately=true",
                  data=json.dumps({"channel": "EMAIL", "to": recipient, "fromEmailAddress": sender,
                                   "contentType": "plainText", "content": REPLY_TEXT}).encode(),
                  method="POST", headers=desk_headers(config, token))
    info = zoho._json(req, "resolution_reply", writing=True)
    thread_id = info.get("id")
    if not clickup.numeric(thread_id) or not matching_thread(info, thread_id, recipient):
        raise SyncFailure("resolution_reply_unverified", uncertain=True)
    return thread_id, info.get("status")


def inspect_reply(config, token, ticket_id, thread_id, recipient):
    if not clickup.numeric(ticket_id) or not clickup.numeric(thread_id):
        raise SyncFailure("resolution_reply_id_unverified", uncertain=True)
    req = Request(zoho.DESK_ROOT + f"/tickets/{ticket_id}/threads/{thread_id}",
                  headers=desk_headers(config, token))
    info = zoho._json(req, "resolution_thread")
    if not matching_thread(info, thread_id, recipient):
        raise SyncFailure("resolution_reply_unverified", uncertain=True)
    return info.get("status")


def desk_headers(config, token):
    return {"Authorization": "Zoho-oauthtoken " + token, "orgId": config.org,
            "Content-Type": "application/json", "Accept": "application/json"}


def is_closed(ticket, config):
    return (str(ticket.get("statusType", "")).casefold() == "closed"
            or str(ticket.get("status", "")).casefold() == config.closed_status.casefold())


def close_ticket(config, token, ticket_id, closed_status):
    if not clickup.numeric(ticket_id):
        raise SyncFailure("invalid_zoho_id")
    # A separate status-only update, called only after confirmed email.
    req = Request(zoho.DESK_ROOT + "/tickets/" + ticket_id,
                  data=json.dumps({"status": closed_status}).encode(), method="PATCH",
                  headers={"Authorization": "Zoho-oauthtoken " + token, "orgId": config.org,
                           "Content-Type": "application/json", "Accept": "application/json"})
    result = zoho._json(req, "resolution_close", writing=True)
    return (str(result.get("id")) == ticket_id and str(result.get("departmentId")) == config.department
            and str(result.get("status", "")).casefold() == closed_status.casefold())


def reserve(config, task_id=None, *, bypass_initial_interval=False):
    if task_id and not config.allows_task(task_id):
        return None
    task_id = task_id or config.only_task_id
    now = timezone.now()
    with transaction.atomic():
        rows = ClickUpHandoff.objects.select_for_update(skip_locked=True).filter(
            state=HandoffState.COMPLETE, destination=config.bridge.destination,
            source_created_at__gte=config.start_at,
            resolution_state__in=(ResolutionState.WAITING, ResolutionState.REPLY_PENDING),
        ).exclude(clickup_task_id="")
        if not (task_id and bypass_initial_interval):
            rows = rows.filter(Q(resolution_checked_at__isnull=True) | Q(resolution_checked_at__lt=now - CHECK_INTERVAL))
        if task_id:
            rows = rows.filter(clickup_task_id=task_id)
        row = rows.order_by(F("resolution_checked_at").asc(nulls_first=True), "source_created_at", "zoho_id").first()
        if row:
            row.resolution_checked_at = now
            row.save(update_fields=["resolution_checked_at"])
        return row


def change(row, expected, state, *, error="", **fields):
    return ClickUpHandoff.objects.filter(pk=row.pk, resolution_state=expected).update(
        resolution_state=state, updated_at=timezone.now(), resolution_error=error, **fields
    ) == 1


def complete(row, expected):
    with transaction.atomic():
        if change(row, expected, ResolutionState.COMPLETE):
            SupportTicket.objects.filter(zoho_ticket_id=row.zoho_id).update(
                status=TicketStatus.CLOSED, updated_at=timezone.now()
            )


def run_once(config, task_id=None, *, bypass_initial_interval=False):
    row = reserve(config, task_id, bypass_initial_interval=bypass_initial_interval)
    if not row:
        return None
    state = row.resolution_state
    try:
        task = fetch_task(config.bridge, row.clickup_task_id)
        task_list = task.get("list")
        if (task.get("id") != row.clickup_task_id or not isinstance(task_list, dict)
                or str(task_list.get("id")) != config.bridge.list_id or task.get("archived") is True):
            change(row, state, ResolutionState.BLOCKED, error="unmatched_clickup_task")
            return ResolutionState.BLOCKED
        status = task.get("status")
        if (not isinstance(status, dict) or str(status.get("status", "")).strip().casefold() != config.status
                or status.get("type") not in {"closed", "done"}):
            if state == ResolutionState.REPLY_PENDING:
                change(row, state, ResolutionState.REVIEW, error="clickup_task_reopened")
                return ResolutionState.REVIEW
            if row.resolution_error:
                change(row, state, ResolutionState.WAITING)
            return ResolutionState.WAITING

        desk = config.bridge.desk
        token = zoho.access_token(desk)
        record = zoho.read_ticket(desk, row.zoho_id, token=token, include_contact=True)
        if (str(record.get("id")) != row.zoho_id or str(record.get("departmentId")) != desk.department
                or record.get("isSpam") is True):
            change(row, state, ResolutionState.BLOCKED, error="unmatched_or_spam_zoho_ticket")
            return ResolutionState.BLOCKED
        if is_closed(record, config):
            complete(row, state)
            return ResolutionState.COMPLETE
        contact = record.get("contact")
        contact_email = email_address(contact.get("email")) if isinstance(contact, dict) else ""
        ticket_email = email_address(record.get("email"))
        recipient = contact_email or ticket_email
        local = SupportTicket.objects.filter(zoho_ticket_id=row.zoho_id).values_list("customer__email", flat=True).first()
        candidates = [address for address in (contact_email, ticket_email, local, config.only_recipient) if address]
        if not recipient or any(address.casefold() != recipient.casefold() for address in candidates):
            next_state = ResolutionState.REVIEW if state == ResolutionState.REPLY_PENDING else ResolutionState.BLOCKED
            change(row, state, next_state, error="resolution_recipient_unverified")
            return next_state

        if state == ResolutionState.WAITING:
            attempted = timezone.now()
            if not change(row, state, ResolutionState.SENDING, resolution_attempted_at=attempted):
                return None
            state = ResolutionState.SENDING
            thread_id, delivery = send_resolution(desk, token, row.zoho_id, recipient, config.sender)
            if not change(row, state, ResolutionState.REPLY_PENDING, resolution_thread_id=thread_id):
                return None
            state = ResolutionState.REPLY_PENDING
        else:
            attempted = row.resolution_attempted_at
            delivery = inspect_reply(desk, token, row.zoho_id, row.resolution_thread_id, recipient)

        if delivery != "SUCCESS":
            if delivery == "PENDING" and attempted and timezone.now() - attempted < REPLY_TIMEOUT:
                return ResolutionState.REPLY_PENDING
            change(row, state, ResolutionState.REVIEW, error="resolution_email_not_confirmed")
            return ResolutionState.REVIEW

        if not change(row, state, ResolutionState.CLOSING):
            return None
        state = ResolutionState.CLOSING
        if not close_ticket(desk, token, row.zoho_id, config.closed_status):
            raise SyncFailure("resolution_close_unverified", uncertain=True)
        complete(row, state)
        return ResolutionState.COMPLETE
    except SyncFailure as exc:
        next_state = ResolutionState.REVIEW if exc.uncertain or state in {ResolutionState.SENDING, ResolutionState.CLOSING} else state
        change(row, state, next_state, error=exc.code)
        return next_state
