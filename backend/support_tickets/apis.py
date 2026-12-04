from uuid import UUID

from django.conf import settings
from django.core.exceptions import ValidationError
from django.http import JsonResponse

from accounts.policies import customer
from core.http import ProtectedAPIView, UncachedAPIView, fail, json_fields
from support_chat.models import ChatConversation

from .models import SupportTicket, TicketCategory, TicketStatus
from .services import TicketSubmissionError, draft_from_chat, submit_reviewed_ticket


def ticket_json(ticket):
    # Do not return the transcript, Zoho ID, or private routing fields.
    return {
        "id": str(ticket.pk), "reference": ticket.reference, "subject": ticket.subject,
        "status": ticket.status, "sync_state": ticket.zoho_sync_state, "label": "Pending" if ticket.status == TicketStatus.OPEN else ticket.get_status_display(),
    }


def deny(request):
    if not request.user.is_authenticated:
        return fail("Sign in to use Studio Shop support.", 401)
    if not customer(request.user):
        return fail("Support tickets are for Studio Shop customers.", 403)
    return None


class OpenTicketsAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request):
        denied = deny(request)
        if denied is not None:
            return denied
        rows = SupportTicket.objects.filter(customer=request.user, status__in=(TicketStatus.OPEN, TicketStatus.IN_PROGRESS))
        return JsonResponse({"tickets": [ticket_json(row) for row in rows.order_by("-updated_at", "-id")[:30]]})


class ChatTicketAPIView(ProtectedAPIView):
    http_method_names = ["get", "post"]

    def get(self, request, conversation_id):
        denied = deny(request)
        if denied is not None:
            return denied
        chat = ChatConversation.objects.filter(pk=conversation_id, customer=request.user).first()
        if chat is None:
            return fail("Conversation not found.", 404)
        ticket = SupportTicket.objects.filter(conversation=chat, customer=request.user).order_by("created_at", "id").first()
        if ticket:
            return JsonResponse({"ticket": ticket_json(ticket)})
        return JsonResponse({
            "draft": draft_from_chat(chat), "zoho_enabled": settings.ZOHO_DESK_ENABLED,
            "categories": [{"value": value, "label": label} for value, label in TicketCategory.choices],
        })

    def post(self, request, conversation_id):
        denied = deny(request)
        if denied is not None:
            return denied
        if not ChatConversation.objects.filter(pk=conversation_id, customer=request.user).exists():
            return fail("Conversation not found.", 404)
        try:
            data = json_fields(request, {"request_key", "subject", "summary", "category", "confirmation", "zoho_consent"})
            key = UUID(data["request_key"])
            fields = {name: data[name].strip() for name in ("subject", "summary", "category")}
        except (KeyError, ValueError, ValidationError):
            return fail("Provide a valid request key, subject, summary and category.")
        if data.get("confirmation") != "submit":
            return fail("Review and explicitly confirm this support ticket before submitting.")
        if (not 1 <= len(fields["subject"]) <= 160 or not 1 <= len(fields["summary"]) <= 1500
                or any("\x00" in field for field in fields.values()) or fields["category"] not in TicketCategory.values):
            return fail("Use a subject up to 160 characters, details up to 1,500 characters, and a listed category.")
        consent = data.get("zoho_consent") == "yes"
        if settings.ZOHO_DESK_ENABLED and not consent:
            # A submission from an old tab must not share data unexpectedly.
            if not SupportTicket.objects.filter(customer=request.user, conversation_id=conversation_id).exists():
                return fail("Reopen the review and confirm what will be sent to Zoho Desk.", 409)
        try:
            ticket, created = submit_reviewed_ticket(conversation_id, request.user, key, fields,
                                                     sync=settings.ZOHO_DESK_ENABLED and consent)
        except TicketSubmissionError as exc:
            return fail(str(exc), 404 if str(exc) == "Conversation not found." else 409)
        return JsonResponse({"ticket": ticket_json(ticket)}, status=201 if created else 200)
