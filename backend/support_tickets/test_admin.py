from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse

from support_chat.models import ChatConversation, ChatMessage, ChatRole

from .models import SupportTicket


class SupportAdminTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model().objects
        cls.customer = users.create_user(email="admin-check-customer@example.test")
        cls.staff = users.create_user(email="admin-check-staff@example.test", is_staff=True)
        cls.superuser = users.create_superuser(email="admin-check-root@example.test", password="demo-test-only")
        conversation = ChatConversation.objects.create(customer=cls.customer, start_key=uuid4())
        message = ChatMessage.objects.create(conversation=conversation, sequence=1, role=ChatRole.ASSISTANT,
                                             text="Synthetic greeting.")
        ticket = SupportTicket.objects.create(customer=cls.customer, conversation=conversation,
                                              request_key=uuid4(), subject="Synthetic ticket", summary="Synthetic summary.")
        cls.records = (("support_chat_chatconversation", conversation), ("support_chat_chatmessage", message),
                       ("support_tickets_supportticket", ticket))

    def test_lists_and_details_are_available_but_read_only_even_to_superuser(self):
        self.client.force_login(self.superuser)
        for meta, record in self.records:
            with self.subTest(meta=meta):
                self.assertEqual(self.client.get(reverse(f"admin:{meta}_changelist")).status_code, 200)
                detail = reverse(f"admin:{meta}_change", args=(record.pk,))
                self.assertEqual(self.client.get(detail).status_code, 200)
                self.assertEqual(self.client.post(detail, {}).status_code, 403)
                self.assertEqual(self.client.get(reverse(f"admin:{meta}_add")).status_code, 403)
                self.assertEqual(self.client.get(reverse(f"admin:{meta}_delete", args=(record.pk,))).status_code, 403)

    def test_staff_requires_model_view_permission_and_customers_cannot_enter_admin(self):
        self.client.force_login(self.customer)
        url = reverse("admin:support_chat_chatmessage_changelist")
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.staff.user_permissions.add(Permission.objects.get(
            content_type__app_label="support_chat", codename="view_chatmessage"))
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin:support_tickets_supportticket_changelist")).status_code, 403)
