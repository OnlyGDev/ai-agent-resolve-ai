import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature

from accounts.models import Address
from catalog.models import Category, Product, ProductVariant

from .models import Order


def shopper(email):
    user = get_user_model().objects.create_user(email)
    address = Address.objects.create(user=user, recipient="Demo Customer", line1="10 Sample Lane",
        city="Lagos", country_code="NG", is_default=True)
    return user, address


def demo_variant(stock=5):
    category = Category.objects.create(slug="workspace", name="Workspace")
    product = Product.objects.create(slug="lamp", name="Arc Desk Lamp", category=category,
        image_url="/static/catalog/lamp.svg")
    return ProductVariant.objects.create(product=product, sku="LAMP", price_minor=6800, stock=stock, is_default=True)


def place(address, *, qty=1, total=None):
    return {"address_id": str(address.pk), "items": [{"slug": "lamp", "quantity": qty}],
            "expected_total_minor": 6800 * qty if total is None else total}


def request_order(client, payload, key):
    csrf = client.get("/api/auth/csrf/").json()["csrf_token"]
    return client.post("/api/demo-orders/", json.dumps(payload), content_type="application/json",
        HTTP_X_CSRFTOKEN=csrf, HTTP_IDEMPOTENCY_KEY=str(key))


class DemoOrderTests(TestCase):
    def setUp(self):
        self.user, self.address = shopper("checkout@example.test")
        self.other, self.other_address = shopper("other@example.test")
        self.variant = demo_variant()
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.user)

    def test_purchase_snapshots_and_server_totals(self):
        response = request_order(self.client, place(self.address, qty=2), uuid4())
        self.assertEqual(response.status_code, 201, response.content)
        order = response.json()["order"]
        self.assertTrue(order["is_demo"])
        self.assertEqual(order["total_minor"], 13600)
        self.assertEqual(order["shipping_minor"], 0)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)
        self.address.line1 = "Changed after order"
        self.address.save()
        self.variant.price_minor = 9900
        self.variant.save()
        persisted = self.client.get(f"/api/demo-orders/{order['id']}/").json()["order"]
        self.assertEqual(persisted["address"]["line1"], "10 Sample Lane")
        self.assertEqual(persisted["items"][0]["unit_price_minor"], 6800)

    def test_replay_is_same_order_and_conflicting_reuse_rejected(self):
        key = uuid4()
        response = request_order(self.client, place(self.address), key)
        replay = request_order(self.client, place(self.address), key)
        self.assertEqual((response.status_code, replay.status_code), (201, 200))
        self.assertEqual(response.json()["order"]["id"], replay.json()["order"]["id"])
        self.assertEqual(request_order(self.client, place(self.address, qty=2), key).status_code, 409)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 4)
        self.assertEqual(Order.objects.count(), 1)

    def test_declines_stale_total_and_insufficient_stock_without_writes(self):
        self.assertEqual(request_order(self.client, place(self.address, total=1), uuid4()).status_code, 409)
        self.assertEqual(request_order(self.client, place(self.address, qty=6), uuid4()).status_code, 409)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 5)
        self.assertEqual(Order.objects.count(), 0)

    def test_order_and_address_access_are_owner_scoped(self):
        self.assertEqual(request_order(self.client, place(self.other_address), uuid4()).status_code, 404)
        result = request_order(self.client, place(self.address), uuid4()).json()["order"]
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(f"/api/demo-orders/{result['id']}/").status_code, 404)

    def test_guest_csrf_and_malformed_cart(self):
        self.assertEqual(self.client.post("/api/demo-orders/", "{}", content_type="application/json").status_code, 403)
        for payload in (place(self.address, qty=0), place(self.address, qty=True), {**place(self.address), "currency": "USD"}):
            self.assertEqual(request_order(self.client, payload, uuid4()).status_code, 400)
        self.client.logout()
        self.assertEqual(request_order(self.client, place(self.address), uuid4()).status_code, 401)


class DemoOrderConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_two_customers_cannot_buy_the_last_item(self):
        variant = demo_variant(stock=1)
        shoppers = [shopper(f"buyer-{index}@example.test") for index in range(2)]
        clients = [Client(enforce_csrf_checks=True) for _ in shoppers]
        for client, (user, _) in zip(clients, shoppers):
            client.force_login(user)
        gate = Barrier(2)

        def purchase(index):
            close_old_connections()
            try:
                gate.wait(timeout=5)
                return request_order(clients[index], place(shoppers[index][1]), uuid4()).status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(purchase, range(2))), [201, 409])
        variant.refresh_from_db()
        self.assertEqual(variant.stock, 0)
        self.assertEqual(Order.objects.count(), 1)
