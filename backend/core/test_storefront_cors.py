from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings


STOREFRONT = "https://resolveai.onlyg.dev"
UNTRUSTED = "https://untrusted.example"
API_HOST = "api-resolveai.onlyg.dev"


@override_settings(
    ALLOWED_HOSTS=[API_HOST],
    CORS_ALLOWED_ORIGINS=[STOREFRONT],
    CSRF_TRUSTED_ORIGINS=[STOREFRONT],
    CSRF_COOKIE_SECURE=True,
    SESSION_COOKIE_SECURE=True,
)
class StorefrontCorsTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True, HTTP_HOST=API_HOST)

    def test_checkout_preflight_allows_csrf_and_idempotency_headers(self):
        response = self.client.options(
            "/api/demo-orders/", secure=True, HTTP_ORIGIN=STOREFRONT,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
            HTTP_ACCESS_CONTROL_REQUEST_HEADERS="content-type,x-csrftoken,idempotency-key",
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Access-Control-Allow-Origin"], STOREFRONT)
        self.assertEqual(response.headers["Access-Control-Allow-Credentials"], "true")
        allowed = {value.strip().lower() for value in response.headers["Access-Control-Allow-Headers"].split(",")}
        self.assertTrue({"content-type", "x-csrftoken", "idempotency-key"} <= allowed)
        self.assertIn("origin", response.headers["Vary"].lower())

    def test_unapproved_origin_and_admin_do_not_get_cors_headers(self):
        bad = self.client.options(
            "/api/auth/login/", secure=True, HTTP_ORIGIN=UNTRUSTED,
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )
        admin = self.client.get("/admin/login/", secure=True, HTTP_ORIGIN=STOREFRONT)
        self.assertNotIn("Access-Control-Allow-Origin", bad.headers)
        self.assertNotIn("Access-Control-Allow-Origin", admin.headers)

    def test_cross_origin_login_respects_csrf_and_issues_host_only_session(self):
        password = "Studio-example-cors-583"
        get_user_model().objects.create_user("cors@example.test", password, first_name="Demo")
        csrf = self.client.get("/api/auth/csrf/", secure=True, HTTP_ORIGIN=STOREFRONT)
        self.assertEqual(csrf.headers["Access-Control-Allow-Origin"], STOREFRONT)
        self.assertTrue(csrf.cookies["csrftoken"]["secure"])
        self.assertFalse(csrf.cookies["csrftoken"]["domain"])
        token = csrf.json()["csrf_token"]
        payload = {"email": "cors@example.test", "password": password}
        for origin, csrf_value in [(UNTRUSTED, token), (STOREFRONT, "")]:
            bad = self.client.post(
                "/api/auth/login/", payload, content_type="application/json",
                secure=True, HTTP_ORIGIN=origin, HTTP_X_CSRFTOKEN=csrf_value,
            )
            self.assertEqual(bad.status_code, 403)
        login = self.client.post(
            "/api/auth/login/", payload, content_type="application/json",
            secure=True, HTTP_ORIGIN=STOREFRONT, HTTP_X_CSRFTOKEN=token,
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.headers["Access-Control-Allow-Origin"], STOREFRONT)
        cookie = login.cookies["sessionid"]
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertFalse(cookie["domain"])
        me = self.client.get("/api/auth/me/", secure=True, HTTP_ORIGIN=STOREFRONT)
        self.assertEqual(me.json()["user"]["email"], "cors@example.test")
