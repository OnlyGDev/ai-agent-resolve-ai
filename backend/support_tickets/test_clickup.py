import json
from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from orders.models import Order

from .clickup import Bridge, deliver_one, discover, post_task, safe_desk_url, task_payload
from .models import ClickUpHandoff, ClickUpPollCheckpoint, HandoffState, SupportTicket, ZohoNoteState, ZohoSyncState
from .zoho import DeskConfig, SyncFailure, post_private_clickup_comment, ticket_payload


NOW = datetime(2026, 12, 6, 15, tzinfo=timezone.utc)
DESK = DeskConfig("10", "20", "app", "secret", "ref")
BRIDGE = Bridge(DESK, "30", "test-only", NOW - timedelta(hours=1))


def fixture(ticket_id="101", age=15, **changes):
    data = {"id": ticket_id, "ticketNumber": "702", "departmentId": DESK.department,
            "webUrl": f"https://desk.zoho.com/support/sample/ShowHomePage.do#Cases/dv/{ticket_id}",
            "createdTime": (NOW - timedelta(minutes=age)).isoformat(),
            "subject": "Sensitive sample subject", "email": "fixture@example.test",
            "description": "Private sample transcript", "contact": {"name": "Private sample name"}}
    data.update(changes)
    return data


class ClickUpBridgeTests(TestCase):
    @override_settings(CLICKUP_ENABLED=False)
    @patch("support_tickets.clickup.access_token")
    def test_disabled_command_does_not_contact_provider(self, access):
        with self.assertRaisesMessage(CommandError, "clickup_disabled"):
            call_command("sync_clickup_tasks", stdout=StringIO())
        access.assert_not_called()

    @patch("support_tickets.clickup.access_token", return_value="mocked")
    @patch("support_tickets.clickup.read_ticket_page")
    @patch("support_tickets.clickup.post_task", return_value=("abc1", "https://app.clickup.com/t/abc1"))
    @patch("support_tickets.clickup.post_private_clickup_comment", return_value="987")
    def test_two_polls_create_one_task_and_no_backfill(self, note, send, read, access):
        read.side_effect = [
            [fixture(age=4), fixture("102", age=75)],
            [fixture(age=4), fixture("102", age=75)],
        ]
        discover(BRIDGE, now=NOW)
        self.assertEqual(deliver_one(BRIDGE), HandoffState.COMPLETE)
        discover(BRIDGE, now=NOW + timedelta(minutes=1))
        self.assertIsNone(deliver_one(BRIDGE))
        send.assert_called_once()
        row = ClickUpHandoff.objects.get()
        self.assertEqual(row.zoho_id, "101")
        self.assertEqual(row.clickup_task_id, "abc1")
        note.assert_called_once_with(DESK, "101", "abc1")
        self.assertEqual(row.zoho_note_state, ZohoNoteState.COMPLETE)
        self.assertEqual(row.zoho_comment_id, "987")
        self.assertIn("desk.zoho.com", task_payload(row)["description"])
        for forbidden in ("Sensitive sample subject", "fixture@example.test", "Private sample"):
            self.assertNotIn(forbidden, str(task_payload(row)))

    @patch("support_tickets.clickup.access_token", return_value="mocked")
    @patch("support_tickets.clickup.read_ticket_page", return_value=[fixture(departmentId="999")])
    def test_unexpected_department_does_not_enqueue_or_advance(self, read, access):
        with self.assertRaisesMessage(SyncFailure, "unexpected_zoho_department"):
            discover(BRIDGE, now=NOW)
        self.assertFalse(ClickUpHandoff.objects.exists())
        self.assertFalse(ClickUpPollCheckpoint.objects.exists())

    @patch("support_tickets.clickup.access_token", return_value="mocked")
    @patch("support_tickets.clickup.read_ticket_page", return_value=[fixture()])
    @patch("support_tickets.clickup.post_task", side_effect=SyncFailure("timeout", uncertain=True))
    def test_unknown_result_and_wrong_destination_are_not_retried(self, send, read, access):
        discover(BRIDGE, now=NOW)
        self.assertIsNone(deliver_one(Bridge(DESK, "31", "other", BRIDGE.start_at)))
        self.assertEqual(deliver_one(BRIDGE), HandoffState.UNCERTAIN)
        self.assertIsNone(deliver_one(BRIDGE))
        send.assert_called_once()

    @patch("support_tickets.clickup.access_token", return_value="mocked")
    @patch("support_tickets.clickup.read_ticket_page")
    def test_full_scan_limit_keeps_checkpoint_and_tasks_unmodified(self, read, access):
        read.return_value = [fixture(str(i), age=5) for i in range(50)]
        with self.assertRaisesMessage(SyncFailure, "zoho_scan_limit_reached"):
            discover(BRIDGE, now=NOW)
        self.assertFalse(ClickUpHandoff.objects.exists())
        self.assertFalse(ClickUpPollCheckpoint.objects.exists())


    def test_clickup_gets_only_fixed_issue_summary_but_zoho_gets_reviewed_words(self):
        remote_id = "101"
        body = "I cannot log in on the checkout page. It shows an error. My email is specimen@example.test, order ZX505."
        customer = get_user_model().objects.create_user(email="specimen@example.test", first_name="Private Person")
        ticket = SupportTicket.objects.create(
            customer=customer, request_key=uuid4(), subject="Private subject", summary=body,
            zoho_ticket_id=remote_id, zoho_sync_state=ZohoSyncState.SYNCED,
        )
        row = ClickUpHandoff(zoho_id=remote_id, zoho_number="702")
        clickup_body = task_payload(row)["description"]
        self.assertIn("Sign-in failed. Area: Checkout. Observed: Error message shown.", clickup_body)
        for private in (body, "Private subject", "specimen@example.test", "ZX505", "Private Person"):
            self.assertNotIn(private, clickup_body)
        self.assertIn(body, ticket_payload(DESK, ticket)["description"])

    def test_missing_delivery_summary_uses_only_the_verified_short_order_reference(self):
        users = get_user_model().objects
        customer = users.create_user(email="shopper@example.test")
        stranger = users.create_user(email="other@example.test")
        order = Order.objects.create(customer=customer, idempotency_key=uuid4(), request_fingerprint="test",
                                     address_snapshot={}, subtotal_minor=0, total_minor=0)
        ticket = SupportTicket.objects.create(
            customer=customer, order=order, request_key=uuid4(), subject="Support request",
            summary="I haven’t gotten my order delivered yet\nDEADBEEF\nshopper@example.test",
            zoho_ticket_id="101", zoho_sync_state=ZohoSyncState.SYNCED,
        )
        row = ClickUpHandoff(zoho_id="101", zoho_number="113")
        output = task_payload(row)["description"]
        reference = order.pk.hex[:8].upper()
        self.assertIn(f"Customer reports order #{reference} hasn't arrived.", output)
        for private in ("DEADBEEF", customer.email, str(order.pk), ticket.summary):
            self.assertNotIn(private, output)
        # Defensive check for historical rows created without model validation.
        Order.objects.filter(pk=order.pk).update(customer=stranger)
        fallback = task_payload(row)["description"]
        self.assertIn("Customer reports an order was not received.", fallback)
        self.assertNotIn(reference, fallback)

    def test_order_lookup_and_return_summary_uses_the_reported_topics(self):
        from support_chat.issue_context import safe_issue_summary
        sample = "can't find an order\n\nCan I return an item?\n\nI want to create support ticket"
        self.assertEqual(safe_issue_summary(sample), "Customer cannot find an order and asked about returning an item.")

    def test_untrusted_source_urls_are_not_copied(self):
        for url in ("https://desk.zoho.com.example.org/101", "https://desk.zoho.com/101?token=secret",
                    "https://desk.zoho.com/102", "https://desk.zoho.com@unrelated.test/101"):
            self.assertEqual(safe_desk_url(url, "101"), "")


    @patch("support_tickets.clickup.access_token", return_value="mocked")
    @patch("support_tickets.clickup.read_ticket_page", return_value=[fixture()])
    @patch("support_tickets.clickup.post_task", return_value=("abc1", "https://app.clickup.com/t/abc1"))
    @patch("support_tickets.clickup.post_private_clickup_comment",
           side_effect=SyncFailure("comment_http_401"))
    def test_note_failure_keeps_clickup_task_and_neither_write_repeats(self, note, send, read, access):
        discover(BRIDGE, now=NOW)
        self.assertEqual(deliver_one(BRIDGE), HandoffState.COMPLETE)
        discover(BRIDGE, now=NOW + timedelta(minutes=1))
        self.assertIsNone(deliver_one(BRIDGE))
        send.assert_called_once()
        note.assert_called_once()
        row = ClickUpHandoff.objects.get()
        self.assertEqual(row.clickup_task_id, "abc1")
        self.assertEqual(row.zoho_note_state, ZohoNoteState.FAILED)
        self.assertEqual(row.zoho_note_error, "comment_http_401")

    @patch("support_tickets.zoho.access_token", return_value="mocked")
    @patch("support_tickets.zoho._json", return_value={"isPublic": False, "id": "987"})
    def test_comment_uses_private_endpoint_and_clickable_canonical_url(self, send, access):
        self.assertEqual(post_private_clickup_comment(DESK, "101", "abc1"), "987")
        req = send.call_args.args[0]
        self.assertEqual(req.full_url, "https://desk.zoho.com/api/v1/tickets/101/comments")
        self.assertEqual(req.get_method(), "POST")
        self.assertEqual(json.loads(req.data), {
            "isPublic": False, "contentType": "html",
            "content": '<p><a href="https://app.clickup.com/t/abc1">Open the linked ClickUp task</a></p>',
        })

    @patch("support_tickets.zoho.access_token", return_value="mocked")
    @patch("support_tickets.zoho._json", return_value={"isPublic": True, "id": "987"})
    def test_unconfirmed_privacy_is_not_reported_as_success(self, send, access):
        with self.assertRaisesMessage(SyncFailure, "comment_privacy_unverified") as err:
            post_private_clickup_comment(DESK, "101", "abc1")
        self.assertTrue(err.exception.uncertain)
        send.assert_called_once()

    @patch("support_tickets.zoho.access_token")
    def test_untrusted_task_or_ticket_id_is_rejected_before_network(self, access):
        for ticket_id, task_id in [("1/threads", "abc"), ("101", 'abc" onclick="evil')]:
            with self.assertRaises(SyncFailure):
                post_private_clickup_comment(DESK, ticket_id, task_id)
        access.assert_not_called()
