import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings

from .models import CustomerProfile


@override_settings(CSRF_TRUSTED_ORIGINS=["http://localhost:5173"])
class CustomerAPITests(TestCase):
    password = "Studio-example-sound-583"
    origin = "http://localhost:5173"

    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)

    def write(self, path, data, method="post"):
        token = self.client.get("/api/auth/csrf/").json()["csrf_token"]
        return getattr(self.client, method)(path, json.dumps(data), content_type="application/json",
            HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN=self.origin)

    def register(self, **kwargs):
        fields = {"email": "Person@Example.TEST", "first_name": "Sam", "last_name": "Studio", "password": self.password}
        return self.write("/api/auth/register/", {**fields, **kwargs})

    def test_profile_requires_session(self):
        self.assertEqual(self.client.get("/api/account/profile/").status_code, 401)

    def test_registration_starts_customer_session_and_profile(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["user"]["email"], "person@example.test")
        user = get_user_model().objects.get(email="person@example.test")
        self.assertFalse(user.is_staff)
        self.assertTrue(CustomerProfile.objects.filter(user=user).exists())
        self.assertEqual(self.client.get("/api/auth/me/").json()["user"]["first_name"], "Sam")

    def test_updates_current_profile_and_rejects_supplied_identity(self):
        self.assertEqual(self.register().status_code, 201)
        other = get_user_model().objects.create_user("other@example.test", self.password, first_name="Other")
        response = self.write("/api/account/profile/", {"first_name": "Updated", "phone": "+234 1234"}, "patch")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["user"]["phone"], "+234 1234")
        self.assertEqual(self.write("/api/account/profile/", {"email": other.email, "is_staff": "true"}, "patch").status_code, 400)
        other.refresh_from_db()
        self.assertEqual(other.first_name, "Other")
        self.assertFalse(other.is_staff)

    def test_login_logout_and_session_revocation(self):
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.write("/api/auth/logout/", {}).status_code, 200)
        self.assertEqual(self.client.get("/api/account/profile/").status_code, 401)
        result = self.write("/api/auth/login/", {"email": "PERSON@EXAMPLE.TEST", "password": self.password})
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get("/api/account/profile/").status_code, 200)

    def test_mutations_need_csrf_and_untrusted_origins_fail(self):
        for path in ("/api/auth/login/", "/api/auth/register/", "/api/auth/logout/"):
            self.assertEqual(self.client.post(path, "{}", content_type="application/json").status_code, 403)
        token = self.client.get("/api/auth/csrf/").json()["csrf_token"]
        result = self.client.patch("/api/account/profile/", "{}", content_type="application/json",
            HTTP_X_CSRFTOKEN=token, HTTP_ORIGIN="https://untrusted.invalid")
        self.assertEqual(result.status_code, 403)

    def test_registration_rejects_privileged_fields_and_weak_passwords(self):
        self.assertEqual(self.register(is_staff="true").status_code, 400)
        self.assertEqual(self.register(password="1234").status_code, 400)
        self.assertFalse(get_user_model().objects.exists())

    def test_duplicate_email_and_staff_login_rejected(self):
        self.assertEqual(self.register().status_code, 201)
        self.write("/api/auth/logout/", {})
        self.assertEqual(self.register(email="pERSON@example.test").status_code, 400)
        get_user_model().objects.create_superuser("admin@example.test", self.password)
        result = self.write("/api/auth/login/", {"email": "admin@example.test", "password": self.password})
        self.assertEqual(result.status_code, 401)
