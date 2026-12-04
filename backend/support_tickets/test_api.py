from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from orders.models import Order
from support_chat.models import ChatConversation, ChatMessage, ChatRole, ReplyState
from support_chat.services import start_conversation

from .models import SupportTicket


@override_settings(ZOHO_DESK_ENABLED=False)
class TicketReviewTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(email="ticket-review@example.test")
        self.other = get_user_model().objects.create_user(email="ticket-other@example.test")
        self.order = Order.objects.create(customer=self.owner, idempotency_key=uuid4(), request_fingerprint="test",
                                          address_snapshot={}, subtotal_minor=0, total_minor=0)
        self.chat, _ = start_conversation(self.owner, uuid4(), self.order)
        self.other_chat, _ = start_conversation(self.other, uuid4())
        self.url = reverse("support-chat-ticket", args=[self.chat.pk])
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.owner)
        self.token = self.client.get("/api/auth/csrf/").json()["csrf_token"]
        self.form = {"request_key": str(uuid4()), "subject": "Tracking page broken",
                     "summary": "The tracking page is blank.", "category": "site_issue", "confirmation": "submit"}

    def post(self, data=None, url=None):
        return self.client.post(url or self.url, data or self.form, content_type="application/json",
                                HTTP_X_CSRFTOKEN=self.token)

    def test_draft_uses_customer_text_only_and_never_creates_ticket(self):
        turn = ChatMessage.objects.create(conversation=self.chat, role=ChatRole.CUSTOMER, sequence=2,
                                          client_message_id=uuid4(), text="Tracking shows a blank page.",
                                          generation_state=ReplyState.COMPLETED)
        ChatMessage.objects.create(conversation=self.chat, role=ChatRole.ASSISTANT, sequence=3,
                                   text="Would you like me to draft a support ticket?", reply_to=turn)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["draft"]["summary"], turn.text)
        snapshot = self.client.get(reverse("support-conversation", args=[self.chat.pk])).json()
        self.assertTrue(snapshot["messages"][-1]["offers_ticket"])
        self.assertFalse(SupportTicket.objects.exists())

    def test_confirmation_and_csrf_required(self):
        self.assertEqual(self.client.post(self.url, self.form, content_type="application/json").status_code, 403)
        self.assertEqual(self.post({**self.form, "confirmation": "no"}).status_code, 400)
        self.assertEqual(self.post({**self.form, "summary": " "}).status_code, 400)
        self.assertFalse(SupportTicket.objects.exists())

    def test_post_creates_local_ticket_then_replays_without_duplicates(self):
        created = self.post()
        self.assertEqual(created.status_code, 201, created.content)
        ticket = SupportTicket.objects.get()
        self.assertEqual(ticket.order_id, self.order.pk)
        self.assertEqual(ticket.customer_id, self.owner.pk)
        self.assertIsNone(ticket.zoho_ticket_id)
        self.assertEqual(created.json()["ticket"]["label"], "Pending")
        self.assertEqual(self.client.get(self.url).json(), created.json())
        self.assertEqual(self.post().status_code, 200)
        self.assertEqual(self.post({**self.form, "summary": "different"}).status_code, 409)
        self.assertEqual(self.post({**self.form, "request_key": str(uuid4())}).json(), created.json())
        self.assertEqual(SupportTicket.objects.count(), 1)

    def test_owner_guard_and_open_ticket_list(self):
        foreign_url = reverse("support-chat-ticket", args=[self.other_chat.pk])
        self.assertEqual(self.client.get(foreign_url).status_code, 404)
        self.assertEqual(self.post(url=foreign_url).status_code, 404)
        self.assertEqual(Client().get(self.url).status_code, 401)
        self.assertEqual(self.post().status_code, 201)
        rows = self.client.get(reverse("support-open-tickets")).json()["tickets"]
        self.assertEqual(len(rows), 1)
        ticket = SupportTicket.objects.get()
        SupportTicket.objects.filter(pk=ticket.pk).update(status="closed")
        self.assertEqual(self.client.get(reverse("support-open-tickets")).json()["tickets"], [])

    def test_explicit_ticket_request_offers_review_even_if_model_does_not_repeat_prompt(self):
        turn = ChatMessage.objects.create(conversation=self.chat, role=ChatRole.CUSTOMER, sequence=2,
                                          client_message_id=uuid4(),
                                          text="Tracking stays blank. Please draft a support ticket.",
                                          generation_state=ReplyState.COMPLETED)
        ChatMessage.objects.create(conversation=self.chat, role=ChatRole.ASSISTANT, sequence=3,
                                   text="I can help you document this issue.", reply_to=turn)
        url = reverse("support-conversation", args=[self.chat.pk])
        self.assertTrue(self.client.get(url).json()["messages"][-1]["offers_ticket"])
        ChatMessage.objects.filter(pk=turn.pk).update(text="Tracking stays blank. Do not create a support ticket.")
        self.assertFalse(self.client.get(url).json()["messages"][-1]["offers_ticket"])
        self.assertFalse(SupportTicket.objects.exists())

    @override_settings(ZOHO_DESK_ENABLED=True)
    def test_review_requires_zoho_disclosure_then_queues_one_confirmed_ticket(self):
        self.assertTrue(self.client.get(self.url).json()["zoho_enabled"])
        self.assertEqual(self.post().status_code, 409)
        self.assertFalse(SupportTicket.objects.exists())
        data={**self.form,"zoho_consent":"yes"}
        self.assertEqual(self.post(data).status_code, 201)
        self.assertEqual(self.post(data).status_code, 200)
        self.assertEqual(SupportTicket.objects.get().zoho_sync_state,"queued")

    def test_submitting_ticket_closes_chat_without_rating(self):
        self.assertEqual(self.post().status_code, 201)
        self.chat.refresh_from_db()
        self.assertEqual(self.chat.feedback_state,"closed")
        self.assertIsNone(self.chat.rating)
        self.assertIsNotNone(self.chat.closed_at)
        response=self.client.get(reverse("support-conversation",args=[self.chat.pk]))
        self.assertEqual(response.json()["conversation"]["close_reason"],"ticket")
        url=reverse("support-message",args=[self.chat.pk])
        self.assertEqual(self.post({"client_message_id":str(uuid4()),"message":"Can you reopen it?"},url=url).status_code,409)
        feedback=reverse("support-feedback",args=[self.chat.pk])
        self.assertEqual(self.post({"action":"rate","rating":"5"},url=feedback).status_code,409)
