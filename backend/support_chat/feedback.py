"""Customer-confirmed chat wrap-up; no model or help desk calls."""
import re
from uuid import uuid4

from django.db import transaction
from django.utils import timezone

from .models import ChatConversation, ChatMessage, ChatRole, FeedbackState, ReplyState
from .services import ChatError, _next_sequence


SOLVED = re.compile(
    r"(?:(?:yes|yeah|yep|ok|okay|great|perfect|thanks|thank you)[, ]+)?(?:"
    r"(?:it|that|this) (?:worked|works(?: now)?|(?:is|has been) (?:working(?: now)?|fixed|solved)|fixed (?:it|the issue|my issue))"
    r"|(?:it|that|this)'s (?:working(?: now)?|fixed|solved)"
    r"|(?:that|it|this) (?:solved (?:it|the issue|my issue)|did the trick)|(?:it )?works now|working now|all good now"
    r"|(?:the )?(?:issue|problem) (?:is )?(?:fixed|solved)"
    r")(?:[, ]+(?:thanks|thank you))?"
)
CONTEXTUAL_YES = {"yes", "yeah", "yep", "yes thanks", "yes thank you", "yes it's good", "yes its good",
                  "yeah it's good", "it's good", "its good", "yes all good", "all good", "yes it did"}
FIX_QUESTION = re.compile(
    r"(?:\b(?:did|does) (?:that|this|it) (?:work|fix (?:it|the issue|the problem)|solve (?:it|the issue))"
    r"|\bis (?:it|that) working(?: now)?)\s*\?\s*[*_]*\s*$",
    re.IGNORECASE,
)


def confirms_resolution(normalized, previous_reply=""):
    if SOLVED.fullmatch(normalized):
        return True
    # A bare yes or "it's good" is too ambiguous unless the immediately
    # preceding assistant reply explicitly asked if the fix worked.
    return normalized in CONTEXTUAL_YES and FIX_QUESTION.search(previous_reply.strip()) is not None


NO_MORE = {"no", "no thanks", "no thank you", "nothing else", "i'm good", "that's all", "that is all", "no other issues"}
MORE = {"yes", "yes please", "yes i do", "i need more help", "i have another issue"}


def normalize(text):
    return " ".join(text.lower().replace("’", "'").replace(",", " ").strip().rstrip(".!?").split())


def _lock(chat_id, customer_id):
    chat = ChatConversation.objects.select_for_update().filter(pk=chat_id, customer_id=customer_id).first()
    if chat is None:
        raise ChatError("Conversation not found.", 404)
    return chat


def _answered(chat):
    return chat.messages.filter(role=ChatRole.ASSISTANT, reply_to__isnull=False).exists()


def _pair(chat, text, assistant, key=None):
    # Save customer input and the fixed reply together, so the wrap-up is still
    # visible after refresh and doesn't send another request to OpenAI.
    sequence = _next_sequence(chat)
    turn = ChatMessage.objects.create(conversation=chat, role=ChatRole.CUSTOMER, sequence=sequence,
                                      text=text, client_message_id=key or uuid4(), generation_state=ReplyState.COMPLETED)
    ChatMessage.objects.create(conversation=chat, role=ChatRole.ASSISTANT, sequence=sequence + 1,
                               text=assistant, reply_to=turn)


def _ensure_idle(chat):
    if chat.messages.filter(generation_state=ReplyState.PROCESSING, attempt_expires_at__gt=timezone.now()).exists():
        raise ChatError("Wait for the current reply before finishing this chat.", 409)


def _apply(chat, action, *, rating=None, text=None, key=None):
    current = chat.feedback_state
    if current == FeedbackState.CLOSED:
        if action == "rate" and chat.rating is not None and chat.rating == rating:
            return  # The same rating can safely be retried after a lost response.
        raise ChatError("This chat has ended. Start a new chat for more help.", 409)
    _ensure_idle(chat)
    if action == "resolved":
        if current == FeedbackState.FOLLOWUP:
            return
        if current != FeedbackState.ACTIVE or not _answered(chat):
            raise ChatError("You can mark an issue fixed after Resolve AI has replied.", 409)
        _pair(chat, text or "That fixed it.", "You’re welcome! Do you need help with anything else?", key)
        chat.feedback_state = FeedbackState.FOLLOWUP
    elif action == "done":
        if current == FeedbackState.RATING:
            return
        if current != FeedbackState.FOLLOWUP:
            raise ChatError("Confirm the issue is fixed before rating the chat.", 409)
        _pair(chat, text or "No, thanks.", "Glad I could help. How would you rate this chat?", key)
        chat.feedback_state = FeedbackState.RATING
    elif action == "more":
        if current == FeedbackState.ACTIVE:
            return
        if current not in (FeedbackState.FOLLOWUP, FeedbackState.RATING):
            raise ChatError("This chat has ended.", 409)
        _pair(chat, text or "I need more help.", "What else can I help you with?", key)
        chat.feedback_state = FeedbackState.ACTIVE
    elif action == "rate":
        if current != FeedbackState.RATING:
            raise ChatError("This chat is not ready for a rating yet.", 409)
        if type(rating) is not int or not 1 <= rating <= 5:
            raise ChatError("Choose a rating from 1 to 5.")
        _pair(chat, f"Rated {rating} out of 5.", "Thanks for your rating. Bye!")
        chat.rating = rating
        chat.closed_at = timezone.now()
        chat.feedback_state = FeedbackState.CLOSED
    else:
        raise ChatError("Choose a valid feedback action.")
    chat.save(update_fields=["feedback_state", "rating", "closed_at", "updated_at"])


def apply_feedback(chat_id, customer_id, action, rating=None):
    # Use the same chat row lock as message generation. Rating and goodbye
    # commit together, and neither a stale tab nor a retry can reopen the chat.
    with transaction.atomic():
        _apply(_lock(chat_id, customer_id), action, rating=rating)


def handle_wrapup_text(chat_id, customer_id, key, text):
    with transaction.atomic():
        chat = _lock(chat_id, customer_id)
        if chat.feedback_state == FeedbackState.CLOSED:
            raise ChatError("This chat has ended. Start a new chat for more help.", 409)
        saved = chat.messages.filter(role=ChatRole.CUSTOMER, client_message_id=key).first()
        if saved:
            if saved.text != text:
                raise ChatError("That message ID was already used with different text.", 409)
            return True
        normalized = normalize(text)
        latest = chat.messages.order_by("-sequence").only("role", "text", "reply_to_id").first()
        previous_reply = latest.text if latest and latest.role == ChatRole.ASSISTANT and latest.reply_to_id else ""
        solved = confirms_resolution(normalized, previous_reply)
        if chat.feedback_state == FeedbackState.ACTIVE and solved and _answered(chat):
            _apply(chat, "resolved", text=text, key=key)
            return True
        if chat.feedback_state == FeedbackState.FOLLOWUP:
            if normalized in NO_MORE:
                _apply(chat, "done", text=text, key=key)
                return True
            if normalized in MORE:
                _apply(chat, "more", text=text, key=key)
                return True
            # If they describe a new problem instead of yes/no, resume normal
            # chat. A negative like "No, the page is still blank" is not a rating.
            _ensure_idle(chat)
            chat.feedback_state = FeedbackState.ACTIVE
            chat.save(update_fields=["feedback_state", "updated_at"])
        return False
