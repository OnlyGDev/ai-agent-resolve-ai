"""Anonymous support. Deliberately separate from customer/order routes."""
import re
from datetime import timedelta
from uuid import UUID, uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import F
from django.http import JsonResponse
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from core.http import ProtectedAPIView, fail, json_fields
from support_tickets.apis import ticket_json
from support_tickets.models import SupportTicket, TicketCategory

from .customer_help import TICKET_FALLBACK, retrieve_help
from .grounded_help import PRIVATE, SENSITIVE, answer_grounded_help
from .models import GuestConversation, GuestRateBucket

SESSION_FIELD = "guest_support_owner"
CHAT_LIFETIME = timedelta(hours=24)
ATTEMPT_LIFETIME = timedelta(seconds=35)
MAX_TURNS = 30
TICKET_OFFER = "Would you like me to draft a support ticket?"
GREETING = "Hi, I’m Resolve AI. I can help you browse Studio Shop, place a demo order, or use the Help Center. What can I help with?"
SIGN_IN = "Please sign in to see your order details or other account information. Don’t share an order reference, password, or payment details here."
LOGIN_HELP = ("Open Sign in and check that you’re using the email address you registered with. "
              "If you still can’t get in, describe what you see without sharing your password. " + TICKET_OFFER)
ORDER_HELP = ("Browse the shop, add the items you want to your bag, then sign in to finish checkout. "
              "Studio Shop is a demo, so it won’t charge your card or ship anything.")
HELP_LINK = {"label": "Studio Shop Help Center"}
UNSUPPORTED = "I can help with Studio Shop questions. For more details, try the Help Center. " + TICKET_OFFER

GREETING_PATTERN = re.compile(r"^(?:hi|hello|hey|good morning|good afternoon|good evening)[!.?\s]*$", re.I)
LOGIN_PATTERN = re.compile(r"\b(?:log\s*in|log\s*on|sign\s*in|login|signin|password|log into|sign into|sign up|create an account)\b", re.I)
ORDER_GUIDANCE = re.compile(
    r"\b(?:how (?:can|do|should|would) (?:i|we|you) (?:order|shop|buy|checkout|check out|place (?:a|an|my) order)|"
    r"how (?:to|does) (?:order|buy|checkout|check out|the checkout work|place (?:a|an|my) order)|"
    r"place (?:a|an) (?:demo )?order|make (?:a|an) (?:demo )?purchase|add .* to (?:my|the|your) (?:cart|bag))\b", re.I)
PRIVATE_REQUEST = re.compile(
    r"\b(?:(?:my|our|this|that|previous|recent|last|own|existing|individual|specific) (?:demo )?(?:order|purchase|shipment|package|parcel|deliver(?:y|ies)|account|address|invoice|payment|support ticket|ticket)s?|"
    r"(?:track|check|find|look up|view|cancel|manage|change) (?:a |an |the |my |this |your )?(?:order|purchases?|shipment|delivery|account|ticket|address|payment|invoice)s?|"
    r"order (?:history|status|tracking|reference|number|id)|order details|where(?:'s| is) (?:my|the) (?:order|shipment|package|parcel)|"
    r"(?:order|shipment|delivery|package|parcel) (?:hasn.t arrived|is late|is missing|never arrived|was delivered)|"
    r"saved addresses|account details|customer records|staff dashboard|admin dashboard|internal tools|staff data)\b", re.I)
ORDER_WORDS = re.compile(r"\b(?:orders?|purchases?|shipments?|deliver(?:y|ies)|packages?|parcels?|invoices?)\b", re.I)
LOGIN_TROUBLE = re.compile(
    r"\b(?:can.t|cannot|couldn.t|unable to|trouble|problem|error|forgot|reset|help)\b", re.I)
ORDER_REFERENCE = re.compile(r"(?:#|\border\b\s*)[0-9a-f]{8}\b|^\s*[0-9a-f]{8}\s*$", re.I)
SECRET_VALUE = re.compile(r"\b(?:password|passcode|cvv|security code|session token|api key)\s*(?:[:=]|is)\s*\S+", re.I)


def fingerprint(value, purpose):
    return salted_hmac("resolve-ai.guest-support." + purpose, value, algorithm="sha256").hexdigest()


def owner(request, create=False):
    key = request.session.get(SESSION_FIELD)
    if not key and create:
        key = uuid4().hex
        request.session[SESSION_FIELD] = key
    return fingerprint(key, "owner") if key else None


def deny_guest(request):
    if not settings.SUPPORT_GUEST_CHAT_ENABLED:
        return fail("Guest chat isn’t available right now.", 503)
    if request.user.is_authenticated:
        return fail("Use the signed-in support chat instead.", 403)
    return None


def quota(request, operation):
    # The upstream socket address is trusted; never accept customer-supplied
    # forwarded headers. On a reverse proxy this becomes a tighter shared cap.
    now = timezone.now()
    window = now.replace(minute=now.minute // 15 * 15, second=0, microsecond=0)
    until = window + timedelta(minutes=15)
    ip = request.META.get("REMOTE_ADDR") or "unknown"
    per_address, global_limit = {
        "create": (40, 150), "message": (75, 200), "ticket": (15, 60)
    }[operation]
    with transaction.atomic():
        for scope, limit in ((ip, per_address), ("global", global_limit)):
            key = fingerprint(f"{operation}:{window.isoformat()}:{scope}", "quota")
            GuestRateBucket.objects.get_or_create(key=key, defaults={"expires_at": until})
            if not GuestRateBucket.objects.filter(pk=key, count__lt=limit).update(count=F("count") + 1):
                transaction.set_rollback(True)
                result = fail("Guest support is busy. Please try again shortly.", 429)
                result["Retry-After"] = str(max(1, int((until - now).total_seconds())))
                return result
    return None


def redacted(text):
    return PRIVATE.sub("[redacted]", SECRET_VALUE.sub("[redacted]", text))


def answer(text):
    normalized = text.replace("’", "'")
    if GREETING_PATTERN.fullmatch(normalized):
        return GREETING, [], False
    # Distinguish generic shopping instructions from decisions about a person's
    # account. The guest view never accesses the order or account tables.
    if ORDER_REFERENCE.search(normalized):
        return SIGN_IN, [], True
    if LOGIN_PATTERN.search(normalized) and LOGIN_TROUBLE.search(normalized) and not ORDER_WORDS.search(normalized):
        return LOGIN_HELP, [], False
    if PRIVATE_REQUEST.search(normalized):
        return SIGN_IN, [], True
    if LOGIN_PATTERN.search(normalized):
        return LOGIN_HELP, [], False
    if ORDER_GUIDANCE.search(normalized):
        return ORDER_HELP, [], False
    section, in_scope = retrieve_help(normalized)
    if in_scope and not SENSITIVE.search(normalized):
        if settings.SUPPORT_CHAT_GROUNDED_HELP and settings.SUPPORT_CHAT_AI_ENABLED and settings.OPENAI_API_KEY:
            reply, citations = answer_grounded_help(redacted(normalized), section)
            if citations:
                return reply, citations, False
            if not section:
                return reply, [help_link()], False
        if section:
            return section.passage, [section.citation], False
        return TICKET_FALLBACK, [help_link()], False
    return UNSUPPORTED, [help_link()], False


def help_link():
    return {**HELP_LINK, "path": reverse("support-help-center")}


def prune_expired(*, batch_size=40):
    """Remove limited expired records, while retaining submitted tickets."""
    now = timezone.now()
    buckets = list(GuestRateBucket.objects.filter(expires_at__lte=now)
                   .order_by("expires_at").values_list("pk", flat=True)[:batch_size * 4])
    if buckets:
        GuestRateBucket.objects.filter(pk__in=buckets, expires_at__lte=now).delete()
    expired = list(GuestConversation.objects.filter(expires_at__lte=now)
                   .order_by("expires_at").values_list("pk", flat=True)[:batch_size])
    if expired:
        GuestConversation.objects.filter(pk__in=expired, expires_at__lte=now).delete()
    return len(expired), len(buckets)


def find(request, conversation_id, *, locked=False):
    key = owner(request)
    if not key:
        return None
    query = GuestConversation.objects
    if locked:
        query = query.select_for_update()
    return query.filter(pk=conversation_id, owner_hash=key, expires_at__gt=timezone.now()).first()


def message(role, text, **values):
    return {
        "id": str(uuid4()), "role": role, "text": text, "citations": [],
        "client_message_id": None, "state": "", "reply_to": None,
        "offers_ticket": role == "assistant" and TICKET_OFFER in text, **values,
    }


def summary(chat):
    title = next((row["text"][:100] for row in chat.messages if row["role"] == "customer"), "New support chat")
    return {
        "id": str(chat.pk), "order_id": None, "updated_at": chat.updated_at.isoformat(),
        "feedback_state": "closed" if chat.closed_at else "active", "rating": None,
        "closed_at": chat.closed_at.isoformat() if chat.closed_at else None,
        "close_reason": "ticket" if chat.closed_at else None, "title": title,
    }


def snapshot(chat):
    return {"conversation": summary(chat), "messages": chat.messages}


def finish(chat, reply, citations, requires_sign_in=False):
    row = chat.messages[-1]
    row["state"] = "completed"
    chat.messages.append(message("assistant", reply, citations=citations, reply_to=row["id"],
                                 requires_sign_in=requires_sign_in))
    chat.pending = None
    chat.pending_since = None
    chat.save(update_fields=("messages", "pending", "pending_since", "updated_at"))


class GuestAPIView(ProtectedAPIView):
    def dispatch(self, request, *args, **kwargs):
        denied = deny_guest(request)
        if denied is not None:
            denied["Cache-Control"] = "no-store, private"
            return denied
        return super().dispatch(request, *args, **kwargs)


class GuestListView(GuestAPIView):
    http_method_names = ["get", "post"]

    def get(self, request):
        key = owner(request)
        rows = list(GuestConversation.objects.filter(owner_hash=key, expires_at__gt=timezone.now())
                    .order_by("-updated_at")[:10]) if key else []
        active = next((chat for chat in rows if not chat.closed_at), None)
        return JsonResponse({"conversations": [summary(chat) for chat in rows],
                             "latest_open": summary(active) if active else None, "ai_enabled": True})

    def post(self, request):
        try:
            data = json_fields(request, {"start_key"})
            start_key = UUID(data["start_key"])
        except (KeyError, ValueError, ValidationError):
            return fail("Provide a valid chat start key.")
        key = owner(request)
        now = timezone.now()
        chat = GuestConversation.objects.filter(owner_hash=key, start_key=start_key).first() if key else None
        if chat:
            if chat.expires_at <= now:
                return fail("This guest chat has expired. Start a new chat.", 410)
            return JsonResponse(snapshot(chat))
        limited = quota(request, "create")
        if limited is not None:
            return limited
        prune_expired()
        chat, created = GuestConversation.objects.get_or_create(
            owner_hash=key or owner(request, create=True), start_key=start_key,
            defaults={"messages": [message("assistant", GREETING)], "expires_at": now + CHAT_LIFETIME},
        )
        return JsonResponse(snapshot(chat), status=201 if created else 200)


class GuestConversationView(GuestAPIView):
    http_method_names = ["get"]

    def get(self, request, conversation_id):
        chat = find(request, conversation_id)
        if chat is None:
            return fail("Conversation not found.", 404)
        if chat.pending and chat.pending_since <= timezone.now() - ATTEMPT_LIFETIME:
            with transaction.atomic():
                chat = find(request, conversation_id, locked=True)
                if chat is None:
                    return fail("Conversation not found.", 404)
                if chat.pending and chat.pending_since <= timezone.now() - ATTEMPT_LIFETIME:
                    finish(chat, UNSUPPORTED, [help_link()])
        return JsonResponse(snapshot(chat))


class GuestMessageView(GuestAPIView):
    http_method_names = ["post"]

    def post(self, request, conversation_id):
        try:
            data = json_fields(request, {"client_message_id", "message"})
            key = UUID(data["client_message_id"])
            text = data["message"].strip()
        except (KeyError, ValueError, ValidationError):
            return fail("Provide a message and valid message ID.")
        if not 1 <= len(text) <= 500 or "\x00" in text:
            return fail("Enter a message of 1 to 500 characters.")

        with transaction.atomic():
            chat = find(request, conversation_id, locked=True)
            if chat is None:
                return fail("Conversation not found.", 404)
            if chat.pending and chat.pending_since <= timezone.now() - ATTEMPT_LIFETIME:
                finish(chat, UNSUPPORTED, [help_link()])
            previous = next((r for r in chat.messages if r["client_message_id"] == str(key)), None)
            if previous:
                if previous["text"] != redacted(text):
                    return fail("This message ID already belongs to another message.", 409)
                return JsonResponse(snapshot(chat))
            if chat.closed_at:
                return fail("This guest chat has ended. Start a new chat for more help.", 409)
            if chat.pending:
                return fail("Wait for the current reply.", 409)
            if len(chat.messages) >= 1 + MAX_TURNS * 2:
                return fail("This guest chat has reached its message limit. Start a new chat for more help.", 429)
            limited = quota(request, "message")
            if limited is not None:
                return limited
            chat.messages.append(message("customer", redacted(text), client_message_id=str(key), state="processing"))
            chat.pending = key
            chat.pending_since = timezone.now()
            chat.save(update_fields=("messages", "pending", "pending_since", "updated_at"))

        # Never hold a database row lock during a provider round trip.
        reply, citations, requires_sign_in = answer(text)
        with transaction.atomic():
            chat = find(request, conversation_id, locked=True)
            if chat is None:
                return fail("Conversation not found.", 404)
            if chat.pending == key:
                finish(chat, reply, citations, requires_sign_in)
            return JsonResponse(snapshot(chat))


class GuestTicketView(GuestAPIView):
    http_method_names = ["get", "post"]

    def get(self, request, conversation_id):
        chat = find(request, conversation_id)
        if chat is None:
            return fail("Conversation not found.", 404)
        existing = SupportTicket.objects.filter(guest_conversation=chat).first()
        if existing:
            return JsonResponse({"ticket": ticket_json(existing)})
        turns = [row["text"] for row in chat.messages if row["role"] == "customer"
                 and not GREETING_PATTERN.fullmatch(row["text"])]
        draft = {"subject": "Issue reported in Studio Shop", "summary": "\n\n".join(turns[-4:])[:1500],
                 "category": TicketCategory.OTHER}
        return JsonResponse({
            "draft": draft, "zoho_enabled": False,
            "categories": [{"value": value, "label": label} for value, label in TicketCategory.choices],
        })

    def post(self, request, conversation_id):
        try:
            data = json_fields(request, {"request_key", "email", "subject", "summary", "category", "confirmation", "zoho_consent"})
            key = UUID(data["request_key"])
            fields = {name: data[name].strip() for name in ("subject", "summary", "category")}
        except (KeyError, ValueError, ValidationError):
            return fail("Provide a valid request key, subject, summary, and category.")
        if data.get("confirmation") != "submit":
            return fail("Review and confirm this support ticket before submitting.")
        email = data.get("email", "").strip()
        try:
            if len(email) > 254:
                raise ValidationError("Email is too long.")
            validate_email(email)
        except ValidationError:
            return fail("Enter a valid email address so support can contact you.")
        if (not 1 <= len(fields["subject"]) <= 160 or not 1 <= len(fields["summary"]) <= 1500
                or any("\x00" in value for value in fields.values()) or fields["category"] not in TicketCategory.values):
            return fail("Use a subject up to 160 characters, details up to 1,500 characters, and a listed category.")
        fields = {**fields, "subject": SECRET_VALUE.sub("[redacted]", fields["subject"]),
                  "summary": SECRET_VALUE.sub("[redacted]", fields["summary"])}
        with transaction.atomic():
            chat = find(request, conversation_id, locked=True)
            if chat is None:
                return fail("Conversation not found.", 404)
            existing = SupportTicket.objects.filter(guest_conversation=chat).first()
            if existing:
                if existing.request_key == key and (email != existing.guest_email or
                        any(getattr(existing, name) != value for name, value in fields.items())):
                    return fail("This submission key was used with different details.", 409)
                return JsonResponse({"ticket": ticket_json(existing)})
            if chat.pending:
                if chat.pending_since > timezone.now() - ATTEMPT_LIFETIME:
                    return fail("Wait for the current reply before submitting this ticket.", 409)
                finish(chat, UNSUPPORTED, [help_link()])
            limited = quota(request, "ticket")
            if limited is not None:
                return limited
            # The address is unverified; do not trigger external contact,
            # send email, or link to an existing customer with the same email.
            ticket = SupportTicket.objects.create(guest_conversation=chat, guest_email=email, request_key=key, **fields)
            chat.closed_at = timezone.now()
            chat.save(update_fields=("closed_at", "updated_at"))
        return JsonResponse({"ticket": ticket_json(ticket)}, status=201)
