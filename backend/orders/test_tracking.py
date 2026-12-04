from datetime import timedelta
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, TestCase
from django.utils import timezone

from shipping.models import EventKind, TrackingEvent

from .models import Order
from .tests import demo_variant, place, request_order, shopper


class OrderTrackingTests(TestCase):
    def setUp(self):
        self.user, self.address = shopper("tracking@example.test")
        self.other, self.other_address = shopper("other-tracking@example.test")
        self.variant = demo_variant(stock=10)
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)

    def create(self, address=None, qty=1):
        response = request_order(self.client, place(address or self.address, qty=qty), uuid4())
        self.assertEqual(response.status_code, 201, response.content)
        return Order.objects.get(pk=response.json()["order"]["id"])

    def tracking(self, order):
        return self.client.get(f"/api/orders/{order.pk}/tracking/")

    def local_example(self):
        token = self.client.get("/api/auth/csrf/").json()["csrf_token"]
        return self.client.post("/api/orders/demo-delayed/", "{}", content_type="application/json", HTTP_X_CSRFTOKEN=token)

    def test_new_checkout_creates_an_order_placed_event(self):
        order = self.create()
        info = self.tracking(order).json()
        self.assertTrue(info["demo"])
        self.assertEqual(info["tracking"]["state"], "placed")
        self.assertEqual(info["events"][0]["kind"], "placed")
        self.assertEqual(order.shipment.expected_at, order.created_at + timedelta(days=5))

    def test_delay_is_computed_and_delivered_overrides_it(self):
        order = self.create()
        shipment = order.shipment
        shipment.expected_at = timezone.now() - timedelta(days=1)
        shipment.save(update_fields=["expected_at"])
        payload = self.tracking(order).json()
        self.assertTrue(payload["tracking"]["is_delayed"])
        self.assertEqual(payload["tracking"]["state"], "delayed")
        TrackingEvent.objects.create(shipment=shipment, kind=EventKind.DELIVERED, occurred_at=timezone.now())
        payload = self.tracking(order).json()
        self.assertEqual(payload["tracking"]["state"], "delivered")
        self.assertFalse(payload["tracking"]["is_delayed"])
        self.assertEqual([event["kind"] for event in payload["events"]], ["placed", "delivered"])

    def test_history_is_private_and_lists_purchase_totals(self):
        first = self.create(qty=2)
        latest = self.create()
        self.client.force_login(self.other)
        private = self.create(self.other_address)
        self.client.force_login(self.user)
        payload = self.client.get("/api/orders/").json()
        self.assertEqual([row["id"] for row in payload["orders"]], [str(latest.pk), str(first.pk)])
        self.assertEqual(payload["orders"][1]["total_minor"], 13600)
        self.assertEqual(payload["orders"][1]["item_count"], 2)
        self.assertEqual(self.tracking(private).status_code, 404)
        self.assertEqual(self.client.get(f"/api/orders/{private.pk}/").status_code, 404)

    def test_history_and_tracking_require_sign_in(self):
        order = self.create()
        self.client.logout()
        self.assertEqual(self.client.get("/api/orders/").status_code, 401)
        self.assertEqual(self.tracking(order).status_code, 401)

    def test_missing_tracking_does_not_invent_events(self):
        order = self.create()
        order.shipment.delete()
        payload = self.tracking(order).json()
        self.assertEqual(payload["tracking"]["state"], "unavailable")
        self.assertEqual(payload["events"], [])

    def test_delayed_example_is_local_only_and_requires_csrf(self):
        self.assertEqual(self.local_example().status_code, 404)
        with patch("orders.history.apis.demo_scenario_enabled", return_value=True):
            self.assertEqual(self.client.post("/api/orders/demo-delayed/", "{}", content_type="application/json").status_code, 403)

    @patch("orders.history.apis.demo_scenario_enabled", return_value=True)
    def test_delayed_example_reuses_order_and_does_not_change_stock(self, enabled):
        first = self.local_example()
        again = self.local_example()
        self.assertEqual((first.status_code, again.status_code), (201, 200))
        self.assertEqual(first.json()["order_id"], again.json()["order_id"])
        order = Order.objects.get(pk=first.json()["order_id"], customer=self.user)
        payload = self.tracking(order).json()
        self.assertTrue(payload["tracking"]["is_delayed"])
        self.assertEqual([event["kind"] for event in payload["events"]], ["placed", "preparing", "shipped"])
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 10)

    def test_order_status_filters_owner_orders_and_keep_their_delivery_group_when_late(self):
        processing = self.create()
        dispatched = self.create()
        delivered = self.create()
        cancelled = self.create()
        now = timezone.now()
        for order, event in ((dispatched, EventKind.SHIPPED), (delivered, EventKind.DELIVERED),
                             (cancelled, EventKind.CANCELLED)):
            shipment = order.shipment
            shipment.expected_at = now - timedelta(days=1)
            shipment.save(update_fields=["expected_at"])
            TrackingEvent.objects.create(shipment=shipment, kind=event, occurred_at=now)
        self.client.force_login(self.other)
        self.create(self.other_address)
        self.client.force_login(self.user)
        for status, order in (("processing", processing), ("in_transit", dispatched),
                              ("delivered", delivered), ("cancelled", cancelled)):
            response = self.client.get("/api/orders/", {"status": status})
            self.assertEqual(response.status_code, 200, response.content)
            self.assertEqual(response.json()["total"], 1)
            self.assertEqual(response.json()["orders"][0]["id"], str(order.pk))
        self.assertEqual(self.client.get("/api/orders/?status=in_transit").json()["orders"][0]["tracking"]["state"], "delayed")
        self.assertEqual(self.client.get("/api/orders/?status=approved").status_code, 400)

    def test_status_filter_is_applied_before_pagination(self):
        delivered = self.create()
        TrackingEvent.objects.create(shipment=delivered.shipment, kind=EventKind.DELIVERED, occurred_at=timezone.now())
        Order.objects.bulk_create([
            Order(customer=self.user, idempotency_key=uuid4(), request_fingerprint="filter-test",
                  address_snapshot={}, currency="USD", subtotal_minor=0, shipping_minor=0, total_minor=0)
            for _ in range(21)
        ])
        self.assertEqual(self.client.get("/api/orders/").json()["pages"], 2)
        response = self.client.get("/api/orders/?status=delivered").json()
        self.assertEqual(response["pages"], 1)
        self.assertEqual([row["id"] for row in response["orders"]], [str(delivered.pk)])
