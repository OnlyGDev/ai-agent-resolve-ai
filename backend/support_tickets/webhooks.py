"""Accept only signed, list-scoped ClickUp closing events."""
import hashlib
import hmac
import json
import re

from django.conf import settings
from django.core.exceptions import RequestDataTooBig
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from kombu.exceptions import OperationalError

from . import resolution
from .models import ClickUpHandoff, HandoffState, ResolutionState
from .tasks import deliver_clickup_resolution
from .zoho import SyncFailure

MAX_BODY = 64 * 1024
TASK_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


def is_close_event(payload, config):
    if payload.get("event") != "taskStatusUpdated":
        return False
    if "list_id" in payload and str(payload["list_id"]) != config.bridge.list_id:
        return False
    items = payload.get("history_items")
    if not isinstance(items, list):
        return False
    for item in items:
        if not isinstance(item, dict) or item.get("field") != "status":
            continue
        if "parent_id" in item and str(item["parent_id"]) != config.bridge.list_id:
            continue
        before, after = item.get("before"), item.get("after")
        if not isinstance(before, dict) or not isinstance(after, dict):
            continue  # A task created in a terminal state is not a close event.
        previous = str(before.get("status", "")).strip().casefold()
        current = str(after.get("status", "")).strip().casefold()
        if previous != current == config.status and after.get("type") in {"closed", "done"}:
            return True
    return False


@csrf_exempt  # Non-browser POST: require ClickUp's HMAC over the exact raw bytes.
@require_POST
def clickup_resolution_webhook(request):
    secret = settings.CLICKUP_WEBHOOK_SECRET
    webhook_id = settings.CLICKUP_RESOLUTION_WEBHOOK_ID
    if not (settings.CLICKUP_RESOLUTION_WEBHOOK_ENABLED and secret and webhook_id):
        return HttpResponse(status=404)
    sig = request.headers.get("X-Signature", "")
    if not re.fullmatch(r"[A-Fa-f0-9]{64}", sig):
        return HttpResponse(status=403)
    declared = request.META.get("CONTENT_LENGTH")
    try:
        if declared and int(declared) > MAX_BODY:
            return HttpResponse(status=413)
        raw = request.body
    except (ValueError, RequestDataTooBig):
        return HttpResponse(status=413)
    if len(raw) > MAX_BODY:
        return HttpResponse(status=413)
    expected = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sig.lower()):
        return HttpResponse(status=403)
    try:
        payload = json.loads(raw)
    except (ValueError, UnicodeDecodeError, RecursionError):
        return HttpResponse(status=400)
    if not isinstance(payload, dict) or payload.get("webhook_id") != webhook_id:
        return HttpResponse(status=403)
    if not settings.RESOLUTION_SYNC_ENABLED or not settings.SUPPORT_TICKET_CELERY_ENABLED:
        return HttpResponse(status=204)  # Registered and verified, but not authorized to send mail.
    try:
        config = resolution.load_config()
    except SyncFailure:
        return HttpResponse(status=503)
    task_id = payload.get("task_id")
    if (not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id)
            or not config.allows_task(task_id) or not is_close_event(payload, config)):
        return HttpResponse(status=204)
    linked = ClickUpHandoff.objects.filter(
        destination=config.bridge.destination, state=HandoffState.COMPLETE, clickup_task_id=task_id,
        source_created_at__gte=config.start_at,
        resolution_state__in=(ResolutionState.WAITING, ResolutionState.REPLY_PENDING),
    ).exists()
    if not linked:
        return HttpResponse(status=204)
    try:
        deliver_clickup_resolution.apply_async(args=[task_id], retry=False)
    except (OperationalError, OSError):
        # Do not acknowledge an event we failed to put on the queue.
        return HttpResponse(status=503)
    return HttpResponse(status=202)
