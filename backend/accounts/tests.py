from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import User


class AccountModelTests(TestCase):
    def test_create_user_normalizes_email_and_hashes_password(self):
        user = User.objects.create_user(" Person@Example.TEST ", "example-password-for-tests")
        self.assertEqual(user.email, "person@example.test")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertTrue(user.check_password("example-password-for-tests"))
        self.assertEqual(authenticate(email="PERSON@EXAMPLE.TEST", password="example-password-for-tests"), user)

    def test_case_insensitive_email_uniqueness_at_database(self):
        User.objects.create_user("person@example.test")
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.bulk_create([User(email="PERSON@EXAMPLE.TEST")])

    def test_create_superuser_sets_and_checks_admin_flags(self):
        user = User.objects.create_superuser("admin@example.test", "example-password-for-tests")
        self.assertTrue(user.is_staff and user.is_superuser)
        with self.assertRaises(ValueError):
            User.objects.create_superuser("other@example.test", is_staff=False)

    def test_admin_add_user_page_uses_email(self):
        admin = User.objects.create_superuser("owner@example.test", "example-password-for-tests")
        self.client.force_login(admin)
        response = self.client.get("/admin/accounts/user/add/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'name="email"')
        self.assertNotContains(response, 'name="username"')
