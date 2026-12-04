from datetime import timedelta
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from orders.models import Order
from support_chat.models import ChatConversation, ChatMessage, ChatRole, ReplyState

from .models import SupportTicket, TicketStatus


class SupportFoundationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.customer = users.create_user(email="chat-owner@example.test", first_name="Demo", password="only-a-test")
        cls.other = users.create_user(email="chat-other@example.test", first_name="Other", password="only-a-test")
        cls.order = cls.make_order(cls.customer)
        cls.other_order = cls.make_order(cls.other)
        cls.chat = ChatConversation.objects.create(customer=cls.customer, order=cls.order, start_key=uuid4())
        cls.other_chat = ChatConversation.objects.create(customer=cls.other, order=cls.other_order, start_key=uuid4())

    @staticmethod
    def make_order(user):
        return Order.objects.create(customer=user, idempotency_key=uuid4(), request_fingerprint="test",
                                    address_snapshot={}, subtotal_minor=0, total_minor=0)

    def create_prompt(self, **overrides):
        return ChatMessage.objects.create(**({ "conversation": self.chat, "sequence": 2, "role": ChatRole.CUSTOMER,
            "client_message_id": uuid4(), "text": "Where do I find my order?", "generation_state": ReplyState.PENDING } | overrides))

    def create_ticket(self, **overrides):
        return SupportTicket.objects.create(**({ "customer": self.customer, "order": self.order,
            "conversation": self.chat, "request_key": uuid4(), "subject": "Tracking issue",
            "summary": "Customer reviewed summary." } | overrides))

    def test_start_key_deduplicates_per_customer(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ChatConversation.objects.create(customer=self.customer, start_key=self.chat.start_key)
        ChatConversation.objects.create(customer=self.other, start_key=self.chat.start_key)

    def test_conversation_rejects_foreign_order(self):
        with self.assertRaisesMessage(ValidationError, "order must belong"):
            ChatConversation.objects.create(customer=self.customer, order=self.other_order, start_key=uuid4())

    def test_messages_are_ordered_and_do_not_create_tickets(self):
        ChatMessage.objects.create(conversation=self.chat, role=ChatRole.ASSISTANT, text="Hi, Demo!", sequence=1)
        prompt = self.create_prompt()
        ChatMessage.objects.create(conversation=self.chat, role=ChatRole.ASSISTANT, sequence=3,
                                   reply_to=prompt, text="Go to My orders.")
        self.assertEqual(list(self.chat.messages.values_list("sequence", flat=True)), [1, 2, 3])
        self.assertFalse(SupportTicket.objects.exists())

    def test_sequence_customer_request_and_assistant_reply_are_unique(self):
        prompt = self.create_prompt()
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_prompt(sequence=2)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_prompt(sequence=3, client_message_id=prompt.client_message_id)
        response = dict(conversation=self.chat, role=ChatRole.ASSISTANT, reply_to=prompt, text="Reply")
        ChatMessage.objects.create(sequence=3, **response)
        with self.assertRaises(IntegrityError), transaction.atomic():
            ChatMessage.objects.create(sequence=4, **response)

    def test_customer_cannot_be_the_welcome_and_attempt_shape_is_enforced(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_prompt(sequence=1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_prompt(generation_state=ReplyState.PROCESSING)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_prompt(attempt_id=uuid4())

    def test_one_turn_may_be_processing_per_conversation(self):
        attempt = dict(generation_state=ReplyState.PROCESSING, attempt_expires_at=timezone.now() + timedelta(minutes=1))
        self.create_prompt(attempt_id=uuid4(), **attempt)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_prompt(sequence=3, attempt_id=uuid4(), **attempt)
        self.create_prompt(conversation=self.other_chat, attempt_id=uuid4(), **attempt)

    def test_reply_must_follow_a_customer_turn_in_the_same_conversation(self):
        prompt = self.create_prompt()
        with self.assertRaisesMessage(ValidationError, "same conversation"):
            ChatMessage.objects.create(conversation=self.other_chat, role=ChatRole.ASSISTANT, sequence=3,
                                       reply_to=prompt, text="Wrong conversation")
        with self.assertRaisesMessage(ValidationError, "must follow"):
            ChatMessage.objects.create(conversation=self.chat, role=ChatRole.ASSISTANT, sequence=1,
                                       reply_to=prompt, text="Reply before prompt")
        with self.assertRaisesMessage(ValidationError, "cannot be blank"):
            self.create_prompt(sequence=4, text="   ")

    def test_ticket_reference_and_remote_id_are_independent(self):
        ticket = self.create_ticket()
        self.assertRegex(ticket.reference, r"^RA-[0-9A-F]{16}$")
        self.assertEqual(ticket.status, TicketStatus.OPEN)
        self.assertIsNone(ticket.zoho_ticket_id)
        other_ticket = self.create_ticket(conversation=None)
        self.assertNotEqual(ticket.reference, other_ticket.reference)
        with self.assertRaises(IntegrityError), transaction.atomic():
            self.create_ticket(request_key=ticket.request_key)

    def test_ticket_cannot_link_other_customer_or_mismatched_order(self):
        with self.assertRaisesMessage(ValidationError, "conversation must belong"):
            self.create_ticket(conversation=self.other_chat)
        with self.assertRaisesMessage(ValidationError, "order must belong"):
            self.create_ticket(order=self.other_order)
        with self.assertRaisesMessage(ValidationError, "must match"):
            self.create_ticket(order=self.make_order(self.customer))
        with self.assertRaisesMessage(ValidationError, "summary is required"):
            self.create_ticket(summary="   ")

    def test_deleting_conversation_preserves_the_local_ticket(self):
        ticket = self.create_ticket()
        self.chat.delete()
        ticket.refresh_from_db()
        self.assertIsNone(ticket.conversation_id)
        self.assertEqual(ticket.customer_id, self.customer.pk)
