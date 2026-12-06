from datetime import datetime, timedelta, timezone
from io import StringIO
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from .clickup import Bridge, deliver_one, discover, post_task, safe_desk_url, task_payload
from .models import ClickUpHandoff, ClickUpPollCheckpoint, HandoffState
from .zoho import DeskConfig, SyncFailure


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
    def test_two_polls_create_one_task_and_no_backfill(self, send, read, access):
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

    def test_untrusted_source_urls_are_not_copied(self):
        for url in ("https://desk.zoho.com.example.org/101", "https://desk.zoho.com/101?token=secret",
                    "https://desk.zoho.com/102", "https://desk.zoho.com@unrelated.test/101"):
            self.assertEqual(safe_desk_url(url, "101"), "")
