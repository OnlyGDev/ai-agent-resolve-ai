from unittest.mock import patch
from uuid import UUID, uuid4

from asgiref.sync import async_to_sync
from asgiref.testing import ApplicationCommunicator
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from support_tickets.models import SupportTicket, TicketStatus

from .models import ChatConversation, ChatMessage
from .provider import ReplyUnavailable


@override_settings(SUPPORT_CHAT_AI_ENABLED=True, OPENAI_API_KEY="test-only")
class SupportChatApiTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user(email="api-chat@example.test", first_name="Demo")
        self.other = get_user_model().objects.create_user(email="api-other@example.test")
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)
        self.token = self.client.get("/api/auth/csrf/").json()["csrf_token"]

    def post(self, url, data):
        return self.client.post(url, data, content_type="application/json", HTTP_X_CSRFTOKEN=self.token)

    def launch(self):
        return self.post("/api/support/conversations/", {"start_key": str(uuid4())}).json()["conversation"]["id"]

    def test_idempotent_named_greeting_and_no_ticket(self):
        data = {"start_key": str(uuid4())}
        first = self.post("/api/support/conversations/", data)
        replay = self.post("/api/support/conversations/", data)
        self.assertEqual((first.status_code, replay.status_code), (201, 200))
        self.assertEqual(first.json(), replay.json())
        self.assertEqual(first.json()["messages"][0]["text"], "Hi, Demo! How can I help you today?")
        self.assertFalse(SupportTicket.objects.exists())

    def test_guest_csrf_and_cross_account_guards(self):
        cid = self.launch()
        self.assertEqual(self.client.post(f"/api/support/conversations/{cid}/messages/", {},
                                         content_type="application/json").status_code, 403)
        self.assertEqual(Client().get("/api/support/conversations/").status_code, 401)
        stranger = Client()
        stranger.force_login(self.other)
        self.assertEqual(stranger.get(f"/api/support/conversations/{cid}/").status_code, 404)
        self.assertEqual(stranger.post(f"/api/support/conversations/{cid}/messages/", {},
                                       content_type="application/json").status_code, 404)
        self.assertEqual(stranger.get("/api/support/conversations/").json()["conversations"], [])

    @patch("support_chat.services.generate_reply", return_value="What happened?")
    def test_saved_reply_and_reuse(self, reply):
        cid = self.launch()
        url = f"/api/support/conversations/{cid}/messages/"
        data = {"client_message_id": str(uuid4()), "message": "I’d like to report an issue."}
        first = self.post(url, data)
        self.assertEqual(first.status_code, 200, first.content)
        self.assertEqual([m["role"] for m in first.json()["messages"]], ["assistant", "customer", "assistant"])
        self.assertEqual(first.json()["messages"][-1]["text"], "What happened?")
        self.assertEqual(self.post(url, data).json(), first.json())
        self.assertEqual(self.post(url, {**data, "message": "Changed"}).status_code, 409)
        reply.assert_called_once_with([{"role": "user", "content": data["message"]}])
        self.assertFalse(SupportTicket.objects.exists())

    @patch("support_chat.services.generate_reply", side_effect=(ReplyUnavailable("down"), "Recovered."))
    def test_retry_reuses_the_existing_customer_turn(self, reply):
        cid = self.launch()
        url = f"/api/support/conversations/{cid}/messages/"
        result = self.post(url, {"client_message_id": str(uuid4()), "message": "Need help."}).json()
        customer = result["messages"][-1]
        self.assertEqual(customer["state"], "failed")
        result = self.post(url + customer["id"] + "/retry/", {}).json()
        self.assertEqual(result["messages"][-1]["text"], "Recovered.")
        self.assertEqual(ChatMessage.objects.filter(role="customer").count(), 1)
        self.assertEqual(reply.call_count, 2)

    @override_settings(SUPPORT_CHAT_AI_ENABLED=False)
    @patch("support_chat.services.generate_reply")
    def test_disabled_has_no_provider_call(self, reply):
        cid = self.launch()
        response = self.post(f"/api/support/conversations/{cid}/messages/", {"client_message_id": str(uuid4()), "message": "Hi"})
        self.assertEqual(response.status_code, 503)
        self.assertEqual(ChatMessage.objects.count(), 1)
        reply.assert_not_called()

    def test_open_ticket_list_is_owner_scoped(self):
        for user, status in ((self.user, TicketStatus.OPEN), (self.user, TicketStatus.CLOSED), (self.other, TicketStatus.OPEN)):
            SupportTicket.objects.create(customer=user, request_key=uuid4(), subject=f"Demo {status}", summary="Synthetic.", status=status)
        rows = self.client.get("/api/support/tickets/").json()["tickets"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], TicketStatus.OPEN)

    @patch("support_chat.services.generate_reply", return_value="Try refreshing your bag.")
    def test_resolved_feedback_is_saved_and_closed_chat_cannot_resume(self, provider):
        cid = self.launch()
        url = f"/api/support/conversations/{cid}/messages/"
        feedback = reverse("support-feedback", args=[cid])
        first = self.post(url, {"client_message_id": str(uuid4()), "message": "I can't add to the bag."}).json()
        first_turn = first["messages"][1]["id"]
        fixed = self.post(url, {"client_message_id": str(uuid4()), "message": "It is working now!"}).json()
        self.assertEqual(fixed["conversation"]["feedback_state"], "followup")
        self.assertIn("anything else?", fixed["messages"][-1]["text"])
        done = self.post(url, {"client_message_id": str(uuid4()), "message": "No, thanks."}).json()
        self.assertEqual(done["conversation"]["feedback_state"], "rating")
        self.assertEqual(self.post(feedback, {"action": "rate", "rating": "6"}).status_code, 400)
        rated = self.post(feedback, {"action": "rate", "rating": "5"}).json()
        self.assertEqual(rated["conversation"]["feedback_state"], "closed")
        self.assertEqual(rated["conversation"]["rating"], 5)
        self.assertIsNotNone(rated["conversation"]["closed_at"])
        self.assertIn("Thanks for your rating", rated["messages"][-1]["text"])
        self.assertEqual(self.client.get(f"/api/support/conversations/{cid}/").json(), rated)
        self.assertEqual(self.post(feedback, {"action": "rate", "rating": "5"}).json(), rated)
        self.assertEqual(self.post(feedback, {"action": "rate", "rating": "1"}).status_code, 409)
        self.assertEqual(self.post(url, {"client_message_id": str(uuid4()), "message": "More!"}).status_code, 409)
        self.assertEqual(self.post(url + first_turn + "/retry/", {}).status_code, 409)
        self.assertFalse(SupportTicket.objects.exists())
        provider.assert_called_once()

    @patch("support_chat.services.generate_reply", return_value="Try again from your bag.")
    def test_unresolved_response_does_not_close_or_open_ratings(self, provider):
        cid = self.launch()
        url = f"/api/support/conversations/{cid}/messages/"
        feedback = reverse("support-feedback", args=[cid])
        self.assertEqual(self.post(feedback, {"action": "resolved"}).status_code, 409)
        self.post(url, {"client_message_id": str(uuid4()), "message": "Can't add a product."})
        still_broken = self.post(url, {"client_message_id": str(uuid4()), "message": "It is not working now."}).json()
        self.assertEqual(still_broken["conversation"]["feedback_state"], "active")
        self.post(feedback, {"action": "resolved"})
        back = self.post(url, {"client_message_id": str(uuid4()), "message": "No, the bag is still blank."}).json()
        self.assertEqual(back["conversation"]["feedback_state"], "active")
        self.assertIsNone(back["conversation"]["rating"])
        self.assertEqual(provider.call_count, 3)

    def test_feedback_is_csrf_protected_and_owner_scoped(self):
        cid = self.launch()
        feedback = reverse("support-feedback", args=[cid])
        self.assertEqual(self.client.post(feedback, {"action": "resolved"}, content_type="application/json").status_code, 403)
        stranger = Client()
        stranger.force_login(self.other)
        self.assertEqual(stranger.post(feedback, {"action": "rate", "rating": "5"}, content_type="application/json").status_code, 404)

    def test_resume_prefers_latest_owned_unfinished_even_outside_history_page(self):
        active_id = self.launch()
        older_id = self.launch()
        ChatConversation.objects.filter(pk=active_id).update(updated_at=timezone.now())
        for n in range(31):
            ChatConversation.objects.create(customer=self.user, start_key=uuid4(), feedback_state="closed",
                                            rating=5, closed_at=timezone.now())
        ChatConversation.objects.create(customer=self.other, start_key=uuid4(), feedback_state="active")
        row = self.client.get("/api/support/conversations/").json()
        self.assertEqual(len(row["conversations"]), 30)
        self.assertNotIn(active_id, {c["id"] for c in row["conversations"]})
        self.assertEqual(row["latest_open"]["id"], active_id)
        ChatConversation.objects.filter(pk__in=(active_id, older_id)).update(feedback_state="closed", rating=5,
                                                                             closed_at=timezone.now())
        self.assertIsNone(self.client.get("/api/support/conversations/").json()["latest_open"])


class ChatSocketTests(TransactionTestCase):
    def test_socket_requires_session_and_owner_and_emits_revision(self):
        from channels.db import database_sync_to_async
        from channels.auth import AuthMiddlewareStack
        from channels.routing import URLRouter
        from channels.security.websocket import OriginValidator
        from .routing import websocket_urlpatterns

        user = get_user_model().objects.create_user(email="socket-owner@example.test")
        other = get_user_model().objects.create_user(email="socket-other@example.test")
        chat = ChatConversation.objects.create(customer=user, start_key=uuid4())
        client = Client()
        client.force_login(user)
        owner_cookie = client.cookies[settings.SESSION_COOKIE_NAME].value
        stranger = Client()
        stranger.force_login(other)
        stranger_cookie = stranger.cookies[settings.SESSION_COOKIE_NAME].value
        app = OriginValidator(AuthMiddlewareStack(URLRouter(websocket_urlpatterns)), ["http://localhost:5173"])

        def socket(cookie=None, origin="http://localhost:5173"):
            headers = [(b"origin", origin.encode())]
            if cookie:
                headers.append((b"cookie", f"{settings.SESSION_COOKIE_NAME}={cookie}".encode()))
            return ApplicationCommunicator(app, {"type": "websocket", "path": f"/ws/support/{chat.pk}/",
                                                    "headers": headers, "query_string": b""})

        @database_sync_to_async
        def bump():
            ChatConversation.objects.filter(pk=chat.pk).update(updated_at=timezone.now())

        async def scenario():
            for cookie, origin in ((None, "http://localhost:5173"), (stranger_cookie, "http://localhost:5173"),
                                   (owner_cookie, "https://untrusted.example")):
                conn = socket(cookie, origin)
                await conn.send_input({"type": "websocket.connect"})
                self.assertEqual((await conn.receive_output())["type"], "websocket.close")
                await conn.send_input({"type": "websocket.disconnect", "code": 1000})
                await conn.wait()
            conn = socket(owner_cookie)
            await conn.send_input({"type": "websocket.connect"})
            self.assertEqual((await conn.receive_output())["type"], "websocket.accept")
            first = await conn.receive_output()
            await bump()
            second = await conn.receive_output(timeout=5)
            self.assertIn("conversation.changed", second["text"])
            self.assertNotEqual(first["text"], second["text"])
            await conn.send_input({"type": "websocket.disconnect", "code": 1000})
            await conn.wait()

        async_to_sync(scenario)()
