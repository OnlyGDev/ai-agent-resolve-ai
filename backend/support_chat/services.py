from datetime import timedelta
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from .customer_help import TICKET_FALLBACK, prioritizes_public_help, retrieve_help
from .grounded_help import answer_grounded_help
from .models import ChatConversation, ChatMessage, ChatRole, FeedbackState, ReplyState
from .provider import ReplyUnavailable, generate_reply
from .ticket_intake import CONTEXT_PROMPTS, OFFER_REVIEW, intake_reply
from .order_help import answer_order_question
from .issue_context import delivery_report

LEASE = timedelta(seconds=40)
MAX_TURNS = 50
REPLY_BUDGET = 12


class ChatError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def start_conversation(customer, start_key, order=None):
    # Create the chat and greeting in one transaction. Reusing a launch key
    # after a lost response returns the existing chat (including its greeting).
    with transaction.atomic():
        chat, created = ChatConversation.objects.get_or_create(
            customer=customer, start_key=start_key, defaults={"order": order},
        )
        if not created and chat.order_id != (order.pk if order else None):
            raise ChatError("That chat was opened with a different order.", 409)
        if created:
            first_name = customer.first_name.strip()
            greeting = f"Hi, {first_name}! How can I help you today?" if first_name else "Hi! How can I help you today?"
            ChatMessage.objects.create(conversation=chat, role=ChatRole.ASSISTANT, sequence=1, text=greeting)
        return chat, created


def touch(chat):
    ChatConversation.objects.filter(pk=chat.pk).update(updated_at=timezone.now())


def _charge_reply(customer_id):
    # Per-account demo limit; use a shared cache and an edge limit in production.
    key = f"support-chat:customer:{customer_id}"
    if cache.add(key, 1, 60):
        return
    try:
        if cache.incr(key) > REPLY_BUDGET:
            raise ChatError("Too many replies requested. Wait a minute and try again.", 429)
    except ValueError:
        cache.add(key, 1, 60)


def _next_sequence(chat):
    return (chat.messages.aggregate(last=Max("sequence"))["last"] or 0) + 1


def _reserve(chat_id, customer_id, *, client_key=None, text=None, retry_id=None):
    now = timezone.now()
    with transaction.atomic():
        # Lock the chat to allocate sequence numbers and admit one generation.
        # The API already scopes ownership; this second check guards the service.
        chat = ChatConversation.objects.select_for_update().filter(pk=chat_id, customer_id=customer_id).first()
        if chat is None:
            raise ChatError("Conversation not found.", 404)
        if chat.feedback_state == FeedbackState.CLOSED:
            raise ChatError("This chat has ended. Start a new chat for more help.", 409)
        if chat.feedback_state != FeedbackState.ACTIVE:
            raise ChatError("Finish the feedback prompt or choose to keep chatting.", 409)
        expired = chat.messages.filter(generation_state=ReplyState.PROCESSING, attempt_expires_at__lte=now).update(
            generation_state=ReplyState.FAILED, attempt_id=None, attempt_expires_at=None, updated_at=now,
        )
        if expired:
            touch(chat)
        turns = chat.messages.filter(role=ChatRole.CUSTOMER)
        if retry_id:
            message = turns.filter(pk=retry_id).first()
            if message is None:
                raise ChatError("Message not found.", 404)
            if message.generation_state != ReplyState.FAILED:
                return message.pk, None
        else:
            message = turns.filter(client_message_id=client_key).first()
            if message:
                if message.text != text:
                    raise ChatError("That message ID was already used with different text.", 409)
                return message.pk, None
            if turns.count() >= MAX_TURNS:
                raise ChatError("Start a new chat to keep the conversation going.", 409)
        if turns.filter(generation_state=ReplyState.PROCESSING).exists():
            raise ChatError("Wait for the current reply before sending another message.", 409)
        # Retrying an earlier failed prompt after newer turns would inject a
        # late reply at the end of an unrelated exchange.
        if retry_id and turns.filter(sequence__gt=message.sequence).exists():
            raise ChatError("Only the latest failed message can be retried.", 409)
        _charge_reply(customer_id)
        attempt = uuid4()
        if message is None:
            message = ChatMessage.objects.create(
                conversation=chat, role=ChatRole.CUSTOMER, sequence=_next_sequence(chat), text=text,
                client_message_id=client_key, generation_state=ReplyState.PROCESSING,
                attempt_id=attempt, attempt_expires_at=now + LEASE,
            )
        else:
            turns.filter(pk=message.pk).update(generation_state=ReplyState.PROCESSING, attempt_id=attempt,
                                               attempt_expires_at=now + LEASE, updated_at=now)
        touch(chat)
        return message.pk, attempt


def process_turn(chat_id, customer_id, **kwargs):
    message_id, attempt = _reserve(chat_id, customer_id, **kwargs)
    if attempt is None:
        return
    # Build a small recent conversation window. Exclude failed/unanswered older
    # prompts, account metadata, order payloads, API keys, and the greeting.
    current = ChatMessage.objects.get(pk=message_id)
    # An explicit report is an action request, not a public help question.
    recent_intake = (ChatMessage.objects.filter(conversation_id=chat_id, sequence__lt=current.sequence)
                     .order_by("-sequence").values_list("role", "text", "generation_state")[:12])
    asked, details, previous = [], [], None
    for role, text, state in recent_intake:
        if role == ChatRole.ASSISTANT:
            if previous is None:
                previous = text
            if text not in CONTEXT_PROMPTS:
                break
            asked.append(text)
        elif asked and state == ReplyState.COMPLETED:
            details.append(text)
    answer = intake_reply(current.text, previous=previous, previous_details=tuple(reversed(details)), asked=asked)
    order_answer = None
    citations = []
    reports_nonreceipt = delivery_report(current.text)
    if answer is None or (reports_nonreceipt and answer == OFFER_REVIEW):
        section, help_question = retrieve_help(current.text)
        # General troubleshooting uses public help; status uses the customer's order.
        if reports_nonreceipt or not prioritizes_public_help(section, current.text):
            order_answer = answer_order_question(current.conversation, current)
        answer = order_answer.text if order_answer else None
    # Never hold a database lock while calling a provider.
    if answer is None:
        if settings.SUPPORT_CHAT_GROUNDED_HELP:
            answer, citations = answer_grounded_help(current.text, section)
        elif section:
            answer, citations = section.passage, [section.citation]
        elif help_question:
            answer = TICKET_FALLBACK
        else:
            recent = list(ChatMessage.objects.filter(conversation_id=chat_id, sequence__gt=1, sequence__lt=current.sequence, is_order_lookup=False)
                          .order_by("-sequence").values_list("role", "text", "generation_state")[:12])
            messages = [{"role": "user" if role == ChatRole.CUSTOMER else "assistant", "content": text[:650]}
                        for role, text, state in reversed(recent) if role == ChatRole.ASSISTANT or state == ReplyState.COMPLETED]
            messages.append({"role": "user", "content": current.text})
            try:
                answer = generate_reply(messages)
            except ReplyUnavailable:
                pass
    with transaction.atomic():
        chat = ChatConversation.objects.select_for_update().filter(pk=chat_id, customer_id=customer_id).first()
        if chat is None:
            return
        turn = chat.messages.filter(pk=message_id, attempt_id=attempt, generation_state=ReplyState.PROCESSING).first()
        if turn is None:
            return  # A later recovery superseded this attempt.
        if answer:
            ChatMessage.objects.create(conversation=chat, role=ChatRole.ASSISTANT, sequence=_next_sequence(chat),
                                       text=answer, reply_to=turn, is_order_lookup=order_answer is not None,
                                       citations=citations)
        if order_answer and order_answer.order_id is not None:
            chat.order_id = order_answer.order_id
            chat.save(update_fields=["order", "updated_at"])
        chat.messages.filter(pk=turn.pk).update(generation_state=ReplyState.COMPLETED if answer else ReplyState.FAILED,
                                                attempt_id=None, attempt_expires_at=None, is_order_lookup=order_answer is not None, updated_at=timezone.now())
        touch(chat)
