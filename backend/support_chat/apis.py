import re
from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils import timezone

from accounts.policies import customer
from core.http import ProtectedAPIView, UncachedAPIView, fail, json_fields
from orders.models import Order

from .feedback import apply_feedback, handle_wrapup_text
from .models import ChatConversation, FeedbackState, ReplyState
from .services import ChatError, process_turn, start_conversation

MAX_TEXT = 500
TICKET_OFFER = "Would you like me to draft a support ticket?"

TICKET_INTENT = re.compile(
    r"(?:(?:yes|please|sure)[, ]+)?(?:draft|create|open|file) (?:me )?"
    r"(?:a |the )?(?:support )?ticket(?: (?:for|on) (?:this|that|it))?(?: please)?",
    re.IGNORECASE,
)


def explicitly_requests_ticket(text):
    # Keep this as a review hint, never permission to submit. Restrict the
    # match to a clear affirmative last sentence, not an incidental mention.
    last_sentence = re.split(r"(?<=[.!?])\s+", text.strip())[-1]
    return TICKET_INTENT.fullmatch(last_sentence.rstrip(".!?").strip()) is not None



def deny(request):
    if not request.user.is_authenticated:
        return fail("Sign in to use Studio Shop support.", 401)
    if not customer(request.user):
        return fail("Support chat is for Studio Shop customers.", 403)
    return None


def chat_summary(chat):
    return {"id": str(chat.pk), "order_id": str(chat.order_id) if chat.order_id else None,
            "updated_at": chat.updated_at.isoformat(), "feedback_state": chat.feedback_state,
            "rating": chat.rating, "close_reason": ("ticket" if chat.rating is None else "rated") if chat.closed_at else None,
            "closed_at": chat.closed_at.isoformat() if chat.closed_at else None, "title": getattr(chat, "first_text", None) or "New support chat"}


def snapshot(chat):
    now = timezone.now()
    rows = list(chat.messages.order_by("-sequence").select_related("reply_to")[:101])
    return {"conversation": chat_summary(chat), "messages": [{
        "id": str(m.pk), "role": m.role, "text": m.text, "citations": m.citations,
        "client_message_id": str(m.client_message_id) if m.client_message_id else None,
        "state": ReplyState.FAILED if m.generation_state == ReplyState.PROCESSING and m.attempt_expires_at <= now else m.generation_state,
        "reply_to": str(m.reply_to_id) if m.reply_to_id else None,
        "offers_ticket": m.role == "assistant" and (
            TICKET_OFFER.lower() in m.text.lower() or
            (m.reply_to_id is not None and explicitly_requests_ticket(m.reply_to.text))
        ),
    } for m in reversed(rows)]}


def owned(request, conversation_id):
    return ChatConversation.objects.filter(pk=conversation_id, customer=request.user).first()


class ConversationListAPIView(ProtectedAPIView):
    http_method_names = ["get", "post"]

    def get(self, request):
        denied = deny(request)
        if denied is not None:
            return denied
        from django.db.models import OuterRef, Subquery
        from .models import ChatMessage, ChatRole
        first = ChatMessage.objects.filter(conversation=OuterRef("pk"), role=ChatRole.CUSTOMER).order_by("sequence")
        chats = ChatConversation.objects.filter(customer=request.user).annotate(first_text=Subquery(first.values("text")[:1]))
        chats = chats.order_by("-updated_at", "-id")
        latest_open = chats.exclude(feedback_state=FeedbackState.CLOSED).first()
        return JsonResponse({"conversations": [chat_summary(c) for c in chats[:30]],
                             "latest_open": chat_summary(latest_open) if latest_open else None,
                             "ai_enabled": bool(settings.SUPPORT_CHAT_AI_ENABLED and settings.OPENAI_API_KEY)})

    def post(self, request):
        denied = deny(request)
        if denied is not None:
            return denied
        try:
            data = json_fields(request, {"start_key", "order_id"})
            key = UUID(data["start_key"])
            order_id = UUID(data["order_id"]) if "order_id" in data else None
        except (ValidationError, ValueError, KeyError):
            return fail("Provide a valid chat start key and optional order ID.")
        order = None
        if order_id:
            order = Order.objects.filter(pk=order_id, customer=request.user).first()
            if order is None:
                return fail("Order not found.", 404)
        try:
            chat, created = start_conversation(request.user, key, order)
        except ChatError as exc:
            return fail(str(exc), exc.status)
        return JsonResponse(snapshot(chat), status=201 if created else 200)


class ConversationDetailAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request, conversation_id):
        denied = deny(request)
        if denied is not None:
            return denied
        chat = owned(request, conversation_id)
        return JsonResponse(snapshot(chat)) if chat is not None else fail("Conversation not found.", 404)


class MessageCreateAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request, conversation_id):
        denied = deny(request)
        if denied is not None:
            return denied
        if owned(request, conversation_id) is None:
            return fail("Conversation not found.", 404)
        try:
            data = json_fields(request, {"client_message_id", "message"})
            key = UUID(data["client_message_id"])
            text = data["message"].strip()
        except (ValidationError, ValueError, KeyError):
            return fail("Provide a message and a valid message ID.")
        if not text or len(text) > MAX_TEXT or "\x00" in text:
            return fail(f"Enter a message of 1 to {MAX_TEXT} characters.")
        try:
            if handle_wrapup_text(conversation_id, request.user.pk, key, text):
                return JsonResponse(snapshot(owned(request, conversation_id)))
        except ChatError as exc:
            return fail(str(exc), exc.status)
        return run_turn(request, conversation_id, client_key=key, text=text)


class MessageRetryAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request, conversation_id, message_id):
        denied = deny(request)
        if denied is not None:
            return denied
        if owned(request, conversation_id) is None:
            return fail("Conversation not found.", 404)
        return run_turn(request, conversation_id, retry_id=message_id)



class ConversationFeedbackAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request, conversation_id):
        denied = deny(request)
        if denied is not None:
            return denied
        try:
            data = json_fields(request, {"action", "rating"})
            action = data.get("action", "")
            score = data.get("rating")
            if action == "rate" and score not in {"1", "2", "3", "4", "5"}:
                return fail("Choose a rating from 1 to 5.")
            if action != "rate" and score is not None:
                return fail("A rating is only allowed when closing the chat.")
            apply_feedback(conversation_id, request.user.pk, action, int(score) if score else None)
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        except ChatError as exc:
            return fail(str(exc), exc.status)
        return JsonResponse(snapshot(owned(request, conversation_id)))

def run_turn(request, conversation_id, **kwargs):
    chat = owned(request, conversation_id)
    if chat is None:
        return fail("Conversation not found.", 404)
    if chat.feedback_state == FeedbackState.CLOSED:
        return fail("This chat has ended. Start a new chat for more help.", 409)
    if not settings.SUPPORT_CHAT_AI_ENABLED or not settings.OPENAI_API_KEY:
        return fail("AI replies are not enabled on this server.", 503)
    try:
        process_turn(conversation_id, request.user.pk, **kwargs)
    except ChatError as exc:
        return fail(str(exc), exc.status)
    chat = owned(request, conversation_id)
    return JsonResponse(snapshot(chat)) if chat is not None else fail("Conversation not found.", 404)
