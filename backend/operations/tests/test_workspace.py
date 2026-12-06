from datetime import datetime, timedelta, timezone as utc
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from operations.metrics import attention, sales, stock_report, zoho_link
from orders.models import Order, OrderItem
from orders.tests import demo_variant, place, request_order, shopper
from shipping.models import EventKind, Shipment, TrackingEvent
from support_tickets.models import SupportTicket, TicketStatus, ZohoSyncState

NOW = datetime(2026, 12, 6, 10, tzinfo=utc.utc)
PASSWORD = "test-example-only-very-long"


@override_settings(STAFF_OPERATIONS_ENABLED=True, STAFF_OPERATIONS_TIME_ZONE="Africa/Lagos")
class OperationsTests(TestCase):
    def setUp(self):
        cache.clear()
        users = get_user_model().objects
        self.customer = users.create_user(email="ops-customer@example.test", password=PASSWORD)
        self.admin = users.create_superuser(email="ops-admin@example.test", password=PASSWORD)
        self.staff = users.create_user(email="ops-staff@example.test", password=PASSWORD, is_staff=True)

    def order(self, when, *, status="placed", currency="USD", kind=None, ship=False):
        order = Order.objects.create(customer=self.customer, idempotency_key=uuid4(),
            request_fingerprint="synthetic", address_snapshot={}, currency=currency,
            subtotal_minor=6800, shipping_minor=1000, total_minor=7800, status=status)
        Order.objects.filter(pk=order.pk).update(created_at=when)
        if ship or kind:
            shipment = Shipment.objects.create(order=order, expected_at=NOW - timedelta(hours=1))
            if kind:
                TrackingEvent.objects.create(shipment=shipment, kind=kind, occurred_at=when)
        return order

    def ticket(self, **kwargs):
        return SupportTicket.objects.create(customer=self.customer, request_key=uuid4(),
            subject="Demo operations issue", summary="Synthetic issue", **kwargs)

    def test_sales_use_store_days_and_exclude_both_cancellation_signals(self):
        self.order(NOW - timedelta(hours=2))
        self.order(NOW - timedelta(days=1))
        self.order(NOW - timedelta(days=2))
        self.order(NOW - timedelta(hours=3), status="cancelled")
        self.order(NOW - timedelta(hours=4), kind=EventKind.CANCELLED)
        self.order(NOW - timedelta(hours=4), currency="EUR")
        today = sales("today", NOW)
        self.assertEqual(today["orders"], 2)
        self.assertEqual(today["cancelled"], 2)
        self.assertEqual(today["currencies"], [
            {"currency": "EUR", "orders": 1, "items": 6800, "shipping": 1000, "gross": 7800},
            {"currency": "USD", "orders": 1, "items": 6800, "shipping": 1000, "gross": 7800},
        ])
        self.assertEqual(sales("last_2_days", NOW)["orders"], 3)
        self.assertEqual(sales("last_14_days", NOW)["orders"], 4)
        self.assertEqual(sales("this_month", NOW)["orders"], 4)

    def test_five_units_checkout_updates_read_only_stock_and_demand(self):
        variant = demo_variant(stock=5)
        buyer, address = shopper("inventory-buyer@example.test")
        self.client.force_login(buyer)
        path = "/api/staff/products/"
        self.assertEqual(self.client.get(path).status_code, 403)
        key = uuid4()
        self.assertEqual(request_order(self.client, place(address, qty=5), key).status_code, 201)
        self.assertEqual(request_order(self.client, place(address, qty=5), key).status_code, 200)
        self.assertEqual(request_order(self.client, place(address, qty=1), uuid4()).status_code, 409)
        variant.refresh_from_db()
        self.assertEqual(variant.stock, 0)
        self.client.force_login(self.admin)
        data = self.client.get(path).json()
        self.assertEqual(data["counts"]["out"], 1)
        self.assertEqual(data["restock"][0]["stock"], 0)
        self.assertEqual(data["restock"][0]["units_ordered"], 5)
        self.assertEqual(data["popular"][0]["sku"], "LAMP")
        self.assertEqual(self.client.post(path).status_code, 405)

    def test_demand_ignores_old_and_cancelled_orders(self):
        variant = demo_variant(stock=2)
        records = ((NOW - timedelta(days=7), None, 4), (NOW - timedelta(days=15), None, 9),
                   (NOW - timedelta(days=1), EventKind.CANCELLED, 10))
        for when, kind, units in records:
            order = self.order(when, kind=kind)
            OrderItem.objects.create(order=order, variant=variant, name="Lamp", sku="LAMP",
                image_url="/static/catalog/lamp.svg", unit_price_minor=6800, quantity=units)
        data = stock_report(NOW)
        self.assertEqual(data["counts"]["low"], 1)
        self.assertEqual(data["restock"][0]["units_ordered"], 4)
        self.assertEqual(data["restock"][0]["stock"], 2)

    @patch("operations.assistant.request_openai")
    def test_assistant_can_select_inventory_without_sending_stock_to_model(self, provider):
        demo_variant(stock=0)
        self.client.force_login(self.admin)
        provider.return_value = {"status": "completed", "output": [
            {"type": "function_call", "name": "read_inventory", "arguments": "{}"},
        ]}
        response = self.client.post("/api/staff/ask/", {"question": "Do we need new items?"},
                                    content_type="application/json")
        self.assertEqual(response.json()["data"]["counts"]["out"], 1)
        self.assertNotIn("Arc Desk Lamp", str(provider.call_args.args[1]))

    def test_attention_ignores_delivered_cancelled_and_closed(self):
        delayed = self.order(NOW - timedelta(days=8), ship=True)
        self.order(NOW - timedelta(days=8), kind=EventKind.DELIVERED)
        self.order(NOW - timedelta(days=8), kind=EventKind.CANCELLED)
        active = self.ticket(status=TicketStatus.IN_PROGRESS)
        self.ticket(status=TicketStatus.CLOSED)
        data = attention(NOW)
        self.assertEqual(data["delayed_count"], 1)
        self.assertEqual(data["open_count"], 1)
        self.assertEqual(data["orders"][0]["id"], str(delayed.pk))
        self.assertEqual(data["tickets"][0]["id"], str(active.pk))

    @override_settings(STAFF_ZOHO_TICKET_URL_TEMPLATE="https://desk.zoho.com/agent/demo/tickets/details/{ticket_id}")
    def test_zoho_link_is_only_for_synced_ticket_and_trusted_host(self):
        local = self.ticket()
        linked = self.ticket(zoho_sync_state=ZohoSyncState.SYNCED, zoho_ticket_id="12345")
        self.assertIsNone(zoho_link(local))
        self.assertTrue(zoho_link(linked).endswith("/12345"))
        with self.settings(STAFF_ZOHO_TICKET_URL_TEMPLATE="https://desk.zoho.com.example.org/{ticket_id}"):
            self.assertIsNone(zoho_link(linked))

    def test_admin_only_and_csrf(self):
        path = "/api/staff/dashboard/"
        self.assertEqual(self.client.get(path).status_code, 401)
        for user in (self.customer, self.staff):
            self.client.force_login(user)
            self.assertEqual(self.client.get(path).status_code, 403)
        client = Client(enforce_csrf_checks=True)
        login = "/api/staff/session/"
        body = {"email": self.admin.email, "password": PASSWORD}
        self.assertEqual(client.post(login, body, content_type="application/json").status_code, 403)
        token = client.get("/api/auth/csrf/").json()["csrf_token"]
        result = client.post(login, body, content_type="application/json", HTTP_X_CSRFTOKEN=token)
        self.assertEqual(result.status_code, 200)
        self.assertEqual(client.get(path).status_code, 200)
        self.assertIn("no-store", client.get(path)["Cache-Control"])
        with self.settings(STAFF_OPERATIONS_ENABLED=False):
            self.assertEqual(client.get(path).status_code, 404)

    @patch("operations.assistant.request_openai")
    def test_model_selects_only_approved_queries_and_never_gets_records(self, provider):
        self.client.force_login(self.admin)
        self.ticket()
        provider.return_value = {"status": "completed", "output": [
            {"type": "function_call", "name": "read_open_tickets", "arguments": "{}"},
        ]}
        result = self.client.post("/api/staff/ask/", {"question": "What tickets are open?"},
                                  content_type="application/json")
        self.assertEqual(result.json()["data"]["count"], 1)
        body = provider.call_args.args[1]
        self.assertNotIn("Synthetic issue", str(body))
        self.assertFalse(body["store"])
        provider.return_value["output"][0]["name"] = "delete_tickets"
        response = self.client.post("/api/staff/ask/", {"question": "Delete all tickets."},
                                    content_type="application/json")
        self.assertEqual(response.json()["kind"], "unsupported")
        self.assertEqual(SupportTicket.objects.count(), 1)
