from uuid import UUID

from django.test import Client, SimpleTestCase
from django.urls import resolve, reverse
from django.views import View


class APIContractTests(SimpleTestCase):
    reference = UUID("828a74c2-af56-4436-a661-474b97dc3861")

    def test_named_paths_still_resolve_to_class_based_views(self):
        pk = self.reference
        routes = {
            "health": ("/api/health/", {}),
            "category-list": ("/api/categories/", {}),
            "product-list": ("/api/products/", {}),
            "account-csrf": ("/api/auth/csrf/", {}),
            "account-me": ("/api/auth/me/", {}),
            "account-register": ("/api/auth/register/", {}),
            "account-login": ("/api/auth/login/", {}),
            "account-logout": ("/api/auth/logout/", {}),
            "account-profile": ("/api/account/profile/", {}),
            "address-list": ("/api/account/addresses/", {}),
            "address-detail": (f"/api/account/addresses/{pk}/", {"address_id": pk}),
            "address-default": (f"/api/account/addresses/{pk}/default/", {"address_id": pk}),
            "demo-order-create": ("/api/demo-orders/", {}),
            "demo-order-detail": (f"/api/demo-orders/{pk}/", {"order_id": pk}),
            "customer-orders": ("/api/orders/", {}),
            "demo-delayed-order": ("/api/orders/demo-delayed/", {}),
            "customer-order-detail": (f"/api/orders/{pk}/", {"order_id": pk}),
            "customer-order-tracking": (f"/api/orders/{pk}/tracking/", {"order_id": pk}),
        }
        for name, (url, kwargs) in routes.items():
            with self.subTest(name=name):
                self.assertEqual(reverse(name, kwargs=kwargs), url)
                view = resolve(url).func.view_class
                self.assertTrue(issubclass(view, View))
                self.assertTrue(view.__module__.endswith(".apis"))

    def test_anonymous_auth_posts_require_csrf(self):
        client = Client(enforce_csrf_checks=True)
        for route in ("account-register", "account-login", "account-logout"):
            with self.subTest(route=route):
                response = client.post(reverse(route), "{}", content_type="application/json")
                self.assertEqual(response.status_code, 403)

    def test_session_auth_gets_stay_uncached_and_method_limited(self):
        response = self.client.get(reverse("account-me"))
        self.assertEqual(response.json(), {"user": None})
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(self.client.head(reverse("account-me")).status_code, 405)
        self.assertEqual(self.client.get(reverse("demo-order-create")).status_code, 405)

    def test_health_stays_public(self):
        response = self.client.get(reverse("health"))
        self.assertEqual(response.json(), {"status": "ok", "service": "resolve-ai-api"})
