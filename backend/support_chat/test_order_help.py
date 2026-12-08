from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from orders.models import Order
from shipping.models import EventKind, Shipment, TrackingEvent

from .models import ChatConversation
from .order_help import ASK_REFERENCE, RETRY_REFERENCE
from .issue_context import safe_issue_summary
from .ticket_intake import ASK_FOR_DETAILS


@override_settings(
    SUPPORT_CHAT_AI_ENABLED=True, OPENAI_API_KEY="test-only",
    CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "order-help-tests"}},
)
class OrderHelpTests(TestCase):
    def setUp(self):
        cache.clear()  # TestCase reuses user IDs; don't carry rate limits between tests.
        users=get_user_model().objects
        self.user=users.create_user(email="order-help@example.test")
        self.other=users.create_user(email="order-help-other@example.test")
        self.local=Order.objects.create(customer=self.user, idempotency_key=uuid4(), request_fingerprint="test",
                                        address_snapshot={}, subtotal_minor=0, total_minor=0)
        self.foreign=Order.objects.create(customer=self.other, idempotency_key=uuid4(), request_fingerprint="test",
                                          address_snapshot={}, subtotal_minor=0, total_minor=0)
        shipment=Shipment.objects.create(order=self.local,expected_at=timezone.now()-timedelta(days=2))
        TrackingEvent.objects.create(shipment=shipment,kind=EventKind.SHIPPED,occurred_at=timezone.now()-timedelta(days=3))
        self.client.force_login(self.user)

    def launch(self, **kwargs):
        return self.client.post("/api/support/conversations/",{"start_key":str(uuid4()),**kwargs},
                                content_type="application/json").json()["conversation"]["id"]

    def say(self,cid,text):
        response=self.client.post(f"/api/support/conversations/{cid}/messages/",
                                  {"client_message_id":str(uuid4()),"message":text},content_type="application/json")
        self.assertEqual(response.status_code,200,response.content)
        return response.json()

    @patch("support_chat.services.generate_reply",return_value="How else can I help?")
    def test_asks_then_finds_owned_short_reference_without_model_input(self,provider):
        cid=self.launch()
        result=self.say(cid,"My order has been pending for days. What is the delay?")
        self.assertEqual(result["messages"][-1]["text"],ASK_REFERENCE)
        self.assertIsNone(result["conversation"]["order_id"])
        result=self.say(cid,str(self.foreign.pk))
        self.assertEqual(result["messages"][-1]["text"],RETRY_REFERENCE)
        self.assertIsNone(result["conversation"]["order_id"])
        result=self.say(cid,str(self.local.pk)[:8].upper())
        self.assertIn("is delayed",result["messages"][-1]["text"])
        self.assertIn("doesn’t give a reason",result["messages"][-1]["text"])
        self.assertTrue(result["messages"][-1]["offers_ticket"])
        self.assertEqual(result["conversation"]["order_id"],str(self.local.pk))
        self.assertFalse(provider.called)
        self.say(cid,"How do I change my profile?")
        provider.assert_called_once_with([{"role":"user","content":"How do I change my profile?"}])

    @patch("support_chat.services.generate_reply")
    def test_uses_order_already_attached_to_chat(self,provider):
        cid=self.launch(order_id=str(self.local.pk))
        result=self.say(cid,"Why is my order delayed?")
        self.assertEqual(result["conversation"]["order_id"],str(self.local.pk))
        self.assertIn("Dispatched",result["messages"][-1]["text"])
        provider.assert_not_called()

    @patch("support_chat.services.generate_reply")
    def test_shared_prefix_asks_for_full_ref_without_attaching_order(self,provider):
        for suffix in ("11","22"):
            Order.objects.create(id=UUID(f"abcdef12-0000-4000-8000-0000000000{suffix}"),customer=self.user,
                                 idempotency_key=uuid4(),request_fingerprint="test",address_snapshot={},
                                 subtotal_minor=0,total_minor=0)
        cid=self.launch()
        self.say(cid,"Where is my order?")
        result=self.say(cid,"ABCDEF12")
        self.assertIn("More than one of your orders",result["messages"][-1]["text"])
        self.assertIsNone(result["conversation"]["order_id"])
        provider.assert_not_called()


    @override_settings(SUPPORT_CHAT_GROUNDED_HELP=True)
    @patch("support_chat.services.generate_reply")
    def test_nonreceipt_asks_for_reference_then_offers_review_for_delivered_order(self, provider):
        TrackingEvent.objects.create(shipment=self.local.shipment, kind=EventKind.DELIVERED,
                                     occurred_at=timezone.now() - timedelta(days=1))
        for wording in (
            "I've not gotten my order delivered yet",
            "My order says delivered, but I didn't receive it",
            "I haven't received my package",
        ):
            with self.subTest(wording=wording):
                cid = self.launch()
                if wording == "I've not gotten my order delivered yet":
                    self.assertEqual(self.say(cid, "I'd like to report an issue")["messages"][-1]["text"],
                                     ASK_FOR_DETAILS)
                self.assertIn("order was not received", safe_issue_summary(wording))
                inquiry = self.say(cid, wording)
                self.assertEqual(inquiry["messages"][-1]["text"], ASK_REFERENCE)
                self.assertFalse(inquiry["messages"][-1]["offers_ticket"])
                self.assertIsNone(inquiry["conversation"]["order_id"])
                invalid = self.say(cid, str(self.foreign.pk))
                self.assertEqual(invalid["messages"][-1]["text"], RETRY_REFERENCE)
                answer = self.say(cid, str(self.local.pk)[:8].upper())
                self.assertIn("is marked delivered", answer["messages"][-1]["text"])
                self.assertTrue(answer["messages"][-1]["offers_ticket"])
                self.assertEqual(answer["conversation"]["order_id"], str(self.local.pk))
        provider.assert_not_called()
