from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ZohoSyncState(models.TextChoices):
    LOCAL = "local", "Local only"
    QUEUED = "queued", "Queued"
    SENDING = "sending", "Sending"
    SYNCED = "synced", "Synced"
    FAILED = "failed", "Needs attention"
    UNCERTAIN = "uncertain", "Needs reconciliation"


class TicketStatus(models.TextChoices):
    OPEN = "open", "Open"
    IN_PROGRESS = "in_progress", "In progress"
    RESOLVED = "resolved", "Resolved"
    CLOSED = "closed", "Closed"


class TicketCategory(models.TextChoices):
    ORDER = "order", "Order or delivery"
    PRODUCT = "product", "Product"
    SITE_ISSUE = "site_issue", "Website or checkout issue"
    RETURN = "return", "Return enquiry"
    OTHER = "other", "Other"


def make_ticket_reference():
    return f"RA-{uuid4().hex[:16].upper()}"


class SupportTicket(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    reference = models.CharField(max_length=19, unique=True, default=make_ticket_reference, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="support_tickets", null=True, blank=True)
    guest_email = models.EmailField(blank=True, db_default="")
    guest_conversation = models.OneToOneField("support_chat.GuestConversation", on_delete=models.SET_NULL,
                                             null=True, blank=True, related_name="ticket")
    conversation = models.ForeignKey("support_chat.ChatConversation", on_delete=models.SET_NULL, null=True, blank=True,
                                     related_name="tickets")
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="support_tickets")
    request_key = models.UUIDField()
    subject = models.CharField(max_length=160)
    summary = models.TextField(max_length=5000)
    category = models.CharField(max_length=16, choices=TicketCategory.choices, default=TicketCategory.OTHER)
    status = models.CharField(max_length=16, choices=TicketStatus.choices, default=TicketStatus.OPEN)
    zoho_ticket_id = models.CharField(max_length=64, null=True, blank=True, unique=True)
    zoho_sync_state = models.CharField(max_length=12, choices=ZohoSyncState.choices, default=ZohoSyncState.LOCAL)
    zoho_attempted_at = models.DateTimeField(null=True, blank=True)
    zoho_error = models.CharField(max_length=72, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=("customer", "-created_at", "-id"), name="ticket_customer_recent"),
            models.Index(fields=("status", "-updated_at", "-id"), name="ticket_status_recent"),
            models.Index(fields=("zoho_sync_state", "created_at"), name="ticket_zoho_queue"),
        ]
        constraints = [
            models.UniqueConstraint(fields=("customer", "request_key"), name="ticket_unique_customer_request"),
            models.CheckConstraint(condition=models.Q(status__in=TicketStatus.values), name="ticket_valid_status"),
            models.CheckConstraint(condition=models.Q(category__in=TicketCategory.values), name="ticket_valid_category"),
            models.CheckConstraint(condition=~models.Q(subject="") & ~models.Q(summary=""), name="ticket_required_content"),
            models.CheckConstraint(condition=(
                models.Q(customer__isnull=False, guest_email="", guest_conversation__isnull=True)
                | (models.Q(customer__isnull=True, conversation__isnull=True, order__isnull=True,
                            zoho_sync_state=ZohoSyncState.LOCAL, zoho_ticket_id__isnull=True) & ~models.Q(guest_email=""))
            ), name="ticket_customer_or_local_guest"),
            models.CheckConstraint(condition=~models.Q(zoho_ticket_id=""), name="ticket_zoho_id_not_blank"),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if not self.subject.strip():
            errors["subject"] = "A subject is required."
        if not self.summary.strip():
            errors["summary"] = "A customer-reviewed summary is required."
        if self.order_id and self.customer_id and self.order.customer_id != self.customer_id:
            errors["order"] = "The order must belong to the ticket customer."
        if self.conversation_id and self.customer_id:
            if self.conversation.customer_id != self.customer_id:
                errors["conversation"] = "The conversation must belong to the ticket customer."
            elif self.order_id and "order" not in errors and self.conversation.order_id not in (None, self.order_id):
                errors["order"] = "The order must match the order attached to the conversation."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


class HandoffState(models.TextChoices):
    QUEUED = "queued", "Queued"
    SENDING = "sending", "Delivery started"
    COMPLETE = "complete", "Task linked"
    FAILED = "failed", "Rejected by ClickUp"
    UNCERTAIN = "uncertain", "Verify in ClickUp"


class ZohoNoteState(models.TextChoices):
    SENDING = "sending", "Comment started"
    COMPLETE = "complete", "Private comment posted"
    FAILED = "failed", "Comment rejected"
    UNCERTAIN = "uncertain", "Verify comment in Zoho"



class ResolutionState(models.TextChoices):
    WAITING = "waiting", "Waiting for ClickUp resolution"
    SENDING = "sending", "Resolution email started"
    REPLY_PENDING = "reply_pending", "Waiting for Zoho email confirmation"
    CLOSING = "closing", "Zoho closure started"
    COMPLETE = "complete", "Zoho ticket closed"
    BLOCKED = "blocked", "Not eligible"
    REVIEW = "review", "Needs manual verification"


class ClickUpHandoff(models.Model):
    # Store identifiers only. No contact fields or customer text cross systems.
    zoho_id = models.CharField(primary_key=True, max_length=64)
    zoho_number = models.CharField(max_length=24, blank=True)
    zoho_url = models.URLField(max_length=400, blank=True)
    source_created_at = models.DateTimeField()
    destination = models.CharField(max_length=64)
    clickup_task_id = models.CharField(max_length=64, blank=True)
    clickup_task_url = models.URLField(max_length=400, blank=True)
    zoho_note_state = models.CharField(max_length=12, choices=ZohoNoteState.choices, blank=True)
    zoho_comment_id = models.CharField(max_length=64, blank=True)
    zoho_note_error = models.CharField(max_length=64, blank=True)
    resolution_state = models.CharField(max_length=16, choices=ResolutionState.choices, default=ResolutionState.WAITING)
    resolution_checked_at = models.DateTimeField(null=True, blank=True)
    resolution_attempted_at = models.DateTimeField(null=True, blank=True)
    resolution_thread_id = models.CharField(max_length=64, blank=True)
    resolution_error = models.CharField(max_length=64, blank=True)
    state = models.CharField(max_length=12, choices=HandoffState.choices, default=HandoffState.QUEUED)
    error = models.CharField(max_length=64, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [models.Index(fields=("destination", "state", "source_created_at"), name="clickup_handoff_queue")]


class ClickUpPollCheckpoint(models.Model):
    stream = models.CharField(primary_key=True, max_length=64)
    checked_through = models.DateTimeField()
