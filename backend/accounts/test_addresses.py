import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.db import IntegrityError, close_old_connections, transaction
from django.test import Client, TestCase, TransactionTestCase, skipUnlessDBFeature

from .models import Address


class SavedAddressTests(TestCase):
    path = "/api/account/addresses/"
    form = {
        "label": "Studio", "recipient": "Demo Customer", "line1": "10 Sample Lane",
        "city": "Lagos", "country_code": "ng",
    }

    def setUp(self):
        users = get_user_model().objects
        self.owner = users.create_user("address-owner@example.test")
        self.other = users.create_user("address-other@example.test")
        self.client = Client(enforce_csrf_checks=True)
        self.client.force_login(self.owner)

    def change(self, method, path, data=None):
        csrf = self.client.get("/api/auth/csrf/").json()["csrf_token"]
        return getattr(self.client, method)(path, json.dumps(data or {}), content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf)

    def add(self, **fields):
        response = self.change("post", self.path, {**self.form, **fields})
        self.assertEqual(response.status_code, 201, response.content)
        return response.json()["address"]

    def test_first_address_default_and_country_normalized(self):
        first = self.add()
        self.assertTrue(first["is_default"])
        self.assertEqual(first["country_code"], "NG")
        self.assertFalse(self.add(label="Home")["is_default"])
        self.assertNotIn("user_id", first)
        response = self.client.get(self.path)
        self.assertEqual(response.json()["addresses"][0]["id"], first["id"])
        self.assertIn("no-store", response["Cache-Control"])

    def test_edit_and_default_switch_without_duplicate_default(self):
        first, second = self.add(), self.add(label="Home")
        path = self.path + second["id"] + "/"
        self.assertEqual(self.change("patch", path, {"line2": "Suite 3"}).json()["address"]["line2"], "Suite 3")
        self.assertTrue(self.change("post", path + "default/").json()["address"]["is_default"])
        self.assertTrue(self.change("post", path + "default/").json()["address"]["is_default"])
        self.assertFalse(self.client.get(self.path + first["id"] + "/").json()["address"]["is_default"])
        self.assertEqual(Address.objects.filter(user=self.owner, is_default=True).count(), 1)

    def test_delete_default_promotes_remaining_address(self):
        first, second = self.add(), self.add(label="Home")
        self.assertEqual(self.change("delete", self.path + first["id"] + "/").status_code, 200)
        self.assertTrue(self.client.get(self.path + second["id"] + "/").json()["address"]["is_default"])
        self.assertEqual(self.change("delete", self.path + second["id"] + "/").status_code, 200)
        self.assertEqual(self.client.get(self.path).json()["addresses"], [])

    def test_other_customer_cannot_find_or_modify_address(self):
        private = Address.objects.create(user=self.other, is_default=True, **{**self.form, "country_code": "NG"})
        target = self.path + str(private.pk) + "/"
        self.assertEqual(self.client.get(self.path).json()["addresses"], [])
        self.assertEqual(self.client.get(target).status_code, 404)
        for method, path, data in (
            ("patch", target, {"line1": "Not allowed"}),
            ("delete", target, {}),
            ("post", target + "default/", {}),
        ):
            self.assertEqual(self.change(method, path, data).status_code, 404)
        self.assertEqual(self.client.get(self.path + str(uuid4()) + "/").status_code, 404)
        private.refresh_from_db()
        self.assertEqual(private.line1, self.form["line1"])

    def test_rejects_missing_bad_and_privileged_fields(self):
        for bad in ({"recipient": ""}, {"country_code": "Nigeria"}, {"line1": "bad\naddress"}, {"user": "3"}, {"is_default": "true"}):
            self.assertEqual(self.change("post", self.path, {**self.form, **bad}).status_code, 400)
        self.assertFalse(Address.objects.exists())

    def test_anonymous_access_and_missing_csrf(self):
        item = self.add()
        target = self.path + item["id"] + "/"
        self.assertEqual(self.client.post(self.path, "{}", content_type="application/json").status_code, 403)
        self.assertEqual(self.client.delete(target).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(self.path).status_code, 401)
        self.assertEqual(self.change("post", self.path, self.form).status_code, 401)

    def test_database_enforces_one_default_per_customer(self):
        self.add()
        with self.assertRaises(IntegrityError), transaction.atomic():
            Address.objects.create(user=self.owner, is_default=True, **self.form)
        Address.objects.create(user=self.other, is_default=True, **self.form)
        self.assertEqual(Address.objects.filter(is_default=True).count(), 2)

    def test_saved_address_limit(self):
        Address.objects.bulk_create([Address(user=self.owner, is_default=(n == 0), **self.form) for n in range(20)])
        self.assertEqual(self.change("post", self.path, self.form).status_code, 409)


class AddressConcurrencyTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_concurrent_first_addresses_have_one_default(self):
        owner = get_user_model().objects.create_user("parallel-addresses@example.test")
        clients = [Client(enforce_csrf_checks=True) for _ in range(2)]
        headers = []
        for client in clients:
            client.force_login(owner)
            headers.append(client.get("/api/auth/csrf/").json()["csrf_token"])
        gate = Barrier(2)

        def create(index):
            close_old_connections()
            try:
                gate.wait(timeout=5)
                data = {**SavedAddressTests.form, "label": f"Address {index}"}
                return clients[index].post(SavedAddressTests.path, json.dumps(data), content_type="application/json",
                    HTTP_X_CSRFTOKEN=headers[index]).status_code
            finally:
                close_old_connections()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(list(pool.map(create, range(2))), [201, 201])
        self.assertEqual(Address.objects.filter(user=owner).count(), 2)
        self.assertEqual(Address.objects.filter(user=owner, is_default=True).count(), 1)
