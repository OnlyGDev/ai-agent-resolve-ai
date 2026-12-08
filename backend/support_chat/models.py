from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class ChatRole(models.TextChoices):
    CUSTOMER = "customer", "Customer"
    ASSISTANT = "assistant", "Resolve AI"


class ReplyState(models.TextChoices):
    PENDING = "pending", "Pending"
    PROCESSING = "processing", "Processing"
    COMPLETED = "completed", "Completed"
    FAILED = "failed", "Failed"


class FeedbackState(models.TextChoices):
    ACTIVE = "active", "Active"
    FOLLOWUP = "followup", "Checking if more help is needed"
    RATING = "rating", "Awaiting a rating"
    CLOSED = "closed", "Closed"


class ChatConversation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="chat_conversations")
    order = models.ForeignKey("orders.Order", on_delete=models.SET_NULL, null=True, blank=True, related_name="chat_conversations")
    start_key = models.UUIDField()
    feedback_state = models.CharField(max_length=12, choices=FeedbackState.choices, default=FeedbackState.ACTIVE)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("customer", "start_key"), name="chat_unique_customer_start"),
            models.CheckConstraint(condition=(
                (models.Q(feedback_state=FeedbackState.CLOSED, closed_at__isnull=False)
                 & (models.Q(rating__isnull=True) | models.Q(rating__gte=1, rating__lte=5)))
                | models.Q(feedback_state__in=(FeedbackState.ACTIVE, FeedbackState.FOLLOWUP, FeedbackState.RATING),
                           closed_at__isnull=True, rating__isnull=True)
            ), name="chat_feedback_matches_closure"),
        ]
        indexes = [models.Index(fields=("customer", "-updated_at", "-id"), name="chat_customer_recent")]

    def clean(self):
        super().clean()
        if self.customer_id and self.order_id and self.order.customer_id != self.customer_id:
            raise ValidationError({"order": "The order must belong to the conversation customer."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


class ChatMessage(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    conversation = models.ForeignKey(ChatConversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=12, choices=ChatRole.choices)
    text = models.TextField(max_length=4000)
    is_order_lookup = models.BooleanField(default=False)
    citations = models.JSONField(default=list, blank=True)
    sequence = models.PositiveIntegerField()
    client_message_id = models.UUIDField(null=True, blank=True)
    reply_to = models.OneToOneField("self", on_delete=models.CASCADE, null=True, blank=True, related_name="assistant_reply")
    generation_state = models.CharField(max_length=12, choices=ReplyState.choices, default="", blank=True)
    attempt_id = models.UUIDField(null=True, blank=True)
    attempt_expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ("sequence",)
        constraints = [
            models.UniqueConstraint(fields=("conversation", "sequence"), name="chat_unique_message_sequence"),
            models.UniqueConstraint(fields=("conversation", "client_message_id"), name="chat_unique_client_message"),
            models.CheckConstraint(condition=~models.Q(text=""), name="chat_message_text_not_empty"),
            models.CheckConstraint(
                condition=(
                    models.Q(role=ChatRole.CUSTOMER, sequence__gte=2, client_message_id__isnull=False,
                             reply_to__isnull=True, generation_state__in=ReplyState.values)
                    | (models.Q(role=ChatRole.ASSISTANT, client_message_id__isnull=True, generation_state="")
                       & (models.Q(sequence=1, reply_to__isnull=True)
                          | models.Q(sequence__gte=2, reply_to__isnull=False)))
                ),
                name="chat_message_role_shape",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(generation_state=ReplyState.PROCESSING, attempt_id__isnull=False, attempt_expires_at__isnull=False)
                    | (~models.Q(generation_state=ReplyState.PROCESSING)
                       & models.Q(attempt_id__isnull=True, attempt_expires_at__isnull=True))
                ),
                name="chat_attempt_matches_state",
            ),
            models.UniqueConstraint(fields=("conversation",),
                                    condition=models.Q(generation_state=ReplyState.PROCESSING),
                                    name="chat_one_processing_turn"),
        ]

    def clean(self):
        super().clean()
        if not self.text.strip():
            raise ValidationError({"text": "A message cannot be blank."})
        if self.reply_to_id:
            target = self.reply_to
            if (target.conversation_id != self.conversation_id or target.role != ChatRole.CUSTOMER
                    or self.sequence is None or target.sequence >= self.sequence):
                raise ValidationError({"reply_to": "A reply must follow a customer message in the same conversation."})

    def save(self, *args, **kwargs):
        self.clean()
        return super().save(*args, **kwargs)


class GuestConversation(models.Model):
    """Short-lived anonymous transcript, never linked to an account or order."""

    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    owner_hash = models.CharField(max_length=64)
    start_key = models.UUIDField()
    messages = models.JSONField(default=list)
    pending = models.UUIDField(null=True, blank=True)
    pending_since = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=("owner_hash", "start_key"), name="guest_chat_unique_start")]
        indexes = [models.Index(fields=("owner_hash", "-updated_at"), name="guest_chat_owner_recent")]


class GuestRateBucket(models.Model):
    """Quotas shared by all processes; no raw IP address is stored."""

    key = models.CharField(max_length=64, primary_key=True)
    expires_at = models.DateTimeField(db_index=True)
    count = models.PositiveIntegerField(default=0)
