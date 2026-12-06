"""Local support tickets. Review and submission are intentionally separate."""
from django.db import IntegrityError, transaction
from django.utils import timezone

from support_chat.models import ChatConversation, ChatRole, FeedbackState, ReplyState
from support_chat.ticket_intake import CANCEL, NO_DETAILS, is_report_request, normalize_phrase

from .dispatch import enqueue_after_commit
from .models import SupportTicket, TicketCategory, ZohoSyncState



class TicketSubmissionError(Exception):
    pass


def draft_from_chat(chat):
    # Prefill from customer statements only. Never use a model's speculation,
    # assistant text, or the generic "report an issue" starter as evidence.
    turns = chat.messages.filter(role=ChatRole.CUSTOMER).order_by("-sequence").values_list("text", flat=True)[:50]
    recent = [text for text in turns if not is_report_request(text) and normalize_phrase(text) not in NO_DETAILS | CANCEL][:4]
    summary = "\n\n".join(reversed(recent)).strip()
    return {
        "subject": "Help with an order" if chat.order_id else "Issue reported in Studio Shop",
        "summary": summary[:1500],
        "category": TicketCategory.ORDER if chat.order_id else TicketCategory.OTHER,
    }


def submit_reviewed_ticket(chat_id, customer, request_key, fields, *, sync=False):
    # Only the explicit ticket POST calls this. A model reply, WebSocket
    # notification, or opening a draft cannot create a ticket.
    with transaction.atomic():
        chat = ChatConversation.objects.select_for_update().filter(pk=chat_id, customer=customer).first()
        if chat is None:
            raise TicketSubmissionError("Conversation not found.")
        existing = SupportTicket.objects.filter(customer=customer, request_key=request_key).first()
        if existing is not None:
            if existing.conversation_id != chat.pk or any(getattr(existing, key) != value for key, value in fields.items()):
                raise TicketSubmissionError("That submission key was already used for a different report.")
            return existing, False
        # Each issue thread has one ticket. Locking the parent prevents two
        # simultaneous confirmations (even with different keys) from duplicating it.
        already = SupportTicket.objects.filter(customer=customer, conversation=chat).order_by("created_at", "id").first()
        if already:
            return already, False
        if chat.feedback_state == FeedbackState.CLOSED:
            raise TicketSubmissionError("This chat has ended. Start a new chat to report another issue.")
        if chat.messages.filter(generation_state=ReplyState.PROCESSING, attempt_expires_at__gt=timezone.now()).exists():
            raise TicketSubmissionError("Wait for the current reply before submitting this ticket.")
        try:
            with transaction.atomic():
                ticket = SupportTicket.objects.create(customer=customer, conversation=chat, order_id=chat.order_id,
                                                     request_key=request_key, zoho_sync_state=ZohoSyncState.QUEUED if sync else ZohoSyncState.LOCAL, **fields)
                # Escalating is not the same as solving the issue. Close the
                # chat without a rating in the same transaction as the ticket.
                chat.feedback_state = FeedbackState.CLOSED
                chat.closed_at = timezone.now()
                chat.save(update_fields=["feedback_state", "closed_at", "updated_at"])
        except IntegrityError:
            # A matching request key may have raced from a different chat.
            if SupportTicket.objects.filter(customer=customer, request_key=request_key).exists():
                raise TicketSubmissionError("That submission key was already used for a different report.") from None
            raise
        if sync:
            enqueue_after_commit(ticket.pk)
        return ticket, True
