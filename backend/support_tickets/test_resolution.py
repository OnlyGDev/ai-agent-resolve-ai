from datetime import timedelta
import json
from unittest.mock import Mock, patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from django.utils import timezone

from . import resolution as flow
from .clickup import Bridge
from .models import ClickUpHandoff, HandoffState, ResolutionState, SupportTicket, TicketStatus
from .zoho import DeskConfig, SyncFailure

DESK = DeskConfig("10", "20", "client", "secret", "refresh")
BRIDGE = Bridge(DESK, "30", "test-only", None)
CONF = flow.ResolutionConfig(BRIDGE, timezone.now() - timedelta(hours=1), "closed", "Closed", "support@example.com")
DONE = {"id": "task1", "list": {"id": "30"}, "status": {"status": "Closed", "type": "closed"}}
OPEN = {"id": "101", "departmentId": "20", "status": "Open", "statusType": "Open", "email": None, "contact": {"email": "customer@example.com"}}


class ResolutionTests(TestCase):
    def setUp(self):
        self.row = ClickUpHandoff.objects.create(
            zoho_id="101", source_created_at=timezone.now() - timedelta(minutes=5),
            destination=BRIDGE.destination, state=HandoffState.COMPLETE, clickup_task_id="task1",
        )
        for key, obj in {
            "fetch_task": patch.object(flow, "fetch_task", return_value=DONE),
            "token": patch.object(flow.zoho, "access_token", return_value="access"),
            "ticket": patch.object(flow.zoho, "read_ticket", return_value=OPEN),
            "close": patch.object(flow, "close_ticket", return_value=True),
            "reply": patch.object(flow, "send_resolution", return_value=("123", "SUCCESS")),
        }.items():
            self.addCleanup(obj.stop)
            setattr(self, key, obj.start())

    def again(self):
        ClickUpHandoff.objects.filter(pk=self.row.pk).update(resolution_checked_at=None)
        return flow.run_once(CONF, task_id="task1")

    @override_settings(RESOLUTION_SYNC_ENABLED=False)
    def test_disabled_command_performs_no_provider_calls(self):
        with self.assertRaisesMessage(CommandError, "resolution_sync_disabled"):
            call_command("sync_clickup_resolutions", task="task1")
        self.fetch_task.assert_not_called()

    def test_closes_exact_linked_zoho_ticket_once_and_mirrors_to_shop(self):
        local = SupportTicket.objects.create(
            customer=get_user_model().objects.create_user(email="customer@example.com"),
            request_key=uuid4(), subject="Demo", summary="Demo report", zoho_ticket_id="101",
        )
        order = Mock()
        order.attach_mock(self.reply, "reply")
        order.attach_mock(self.close, "close")
        self.assertEqual(self.again(), ResolutionState.COMPLETE)
        self.assertEqual([c[0] for c in order.mock_calls], ["reply", "close"])
        self.assertIsNone(self.again())
        self.reply.assert_called_once()
        self.ticket.assert_called_once_with(DESK, "101", token="access", include_contact=True)
        self.close.assert_called_once_with(DESK, "access", "101", "Closed")
        local.refresh_from_db()
        self.assertEqual(local.status, TicketStatus.CLOSED)

    def test_wrong_status_or_pre_cutoff_never_closes(self):
        self.fetch_task.return_value = {**DONE, "status": {"status": "Cancelled", "type": "closed"}}
        self.assertEqual(self.again(), ResolutionState.WAITING)
        self.close.assert_not_called()
        self.fetch_task.reset_mock()
        self.row.source_created_at = CONF.start_at - timedelta(seconds=1)
        self.row.save(update_fields=["source_created_at"])
        self.assertIsNone(self.again())
        self.fetch_task.assert_not_called()

    def test_already_closed_ticket_needs_no_write(self):
        self.ticket.return_value = {**OPEN, "status": "Closed"}
        self.assertEqual(self.again(), ResolutionState.COMPLETE)
        self.close.assert_not_called()

    def test_wrong_list_or_department_never_closes(self):
        self.fetch_task.return_value = {**DONE, "list": {"id": "900"}}
        self.assertEqual(self.again(), ResolutionState.BLOCKED)
        self.close.assert_not_called()
        self.fetch_task.return_value = DONE
        self.ticket.return_value = {**OPEN, "departmentId": "999"}
        ClickUpHandoff.objects.filter(pk=self.row.pk).update(resolution_state=ResolutionState.WAITING)
        self.assertEqual(self.again(), ResolutionState.BLOCKED)
        self.close.assert_not_called()

    def test_timeout_does_not_blindly_retry_closure(self):
        self.close.side_effect = SyncFailure("resolution_close_timeout", uncertain=True)
        self.assertEqual(self.again(), ResolutionState.REVIEW)
        self.assertIsNone(self.again())
        self.close.assert_called_once()


    @patch.object(flow, "inspect_reply", return_value="SUCCESS")
    def test_pending_email_waits_for_that_exact_sent_thread(self, inspect):
        self.reply.return_value = ("123", "PENDING")
        self.assertEqual(self.again(), ResolutionState.REPLY_PENDING)
        self.close.assert_not_called()
        self.assertEqual(self.again(), ResolutionState.COMPLETE)
        inspect.assert_called_once_with(DESK, "access", "101", "123", "customer@example.com")
        self.reply.assert_called_once()

    def test_unknown_send_stays_open_and_is_not_repeated(self):
        self.reply.side_effect = SyncFailure("resolution_reply_timeout", uncertain=True)
        self.assertEqual(self.again(), ResolutionState.REVIEW)
        self.assertIsNone(self.again())
        self.reply.assert_called_once()
        self.close.assert_not_called()

    def test_cancelled_or_unverified_recipient_cannot_email_or_close(self):
        self.fetch_task.return_value = {**DONE, "status": {"status": "Cancelled", "type": "closed"}}
        self.assertEqual(self.again(), ResolutionState.WAITING)
        self.fetch_task.return_value = DONE
        self.ticket.return_value = {**OPEN, "contact": {"email": "demo@example.test"}}
        self.assertEqual(self.again(), ResolutionState.BLOCKED)
        self.reply.assert_not_called()
        self.close.assert_not_called()

    def test_reopened_task_with_pending_reply_does_not_close(self):
        self.reply.return_value = ("123", "PENDING")
        self.assertEqual(self.again(), ResolutionState.REPLY_PENDING)
        self.fetch_task.return_value = {**DONE, "status": {"status": "open", "type": "open"}}
        self.assertEqual(self.again(), ResolutionState.REVIEW)
        self.reply.assert_called_once()
        self.close.assert_not_called()


class ResolutionTransportTests(TestCase):
    @patch.object(flow.zoho, "_json", return_value={"id": "101", "departmentId": "20", "status": "Closed"})
    def test_close_sends_only_a_status_update_no_email(self, perform):
        self.assertTrue(flow.close_ticket(DESK, "access", "101", "Closed"))
        req = perform.call_args.args[0]
        self.assertTrue(req.full_url.endswith("/tickets/101"))
        self.assertEqual(req.get_method(), "PATCH")
        self.assertEqual(json.loads(req.data), {"status": "Closed"})

    @patch.object(flow.zoho, "_json", return_value={
        "id": "123", "channel": "EMAIL", "direction": "out", "visibility": "public",
        "to": "customer@example.com", "status": "PENDING",
    })
    def test_reply_is_one_customer_email_without_closure_or_cc(self, perform):
        self.assertEqual(flow.send_resolution(DESK, "access", "101", "customer@example.com",
                                              "support@example.com"), ("123", "PENDING"))
        req = perform.call_args.args[0]
        self.assertEqual(req.get_method(), "POST")
        self.assertTrue(req.full_url.endswith("/101/sendReply?sendImmediately=true"))
        payload = json.loads(req.data)
        self.assertEqual(payload["to"], "customer@example.com")
        self.assertIn("support ticket has been resolved", payload["content"])
        self.assertFalse(set(payload) & {"ticketStatus", "cc", "bcc"})
