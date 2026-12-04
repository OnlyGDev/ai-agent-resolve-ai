from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import SupportTicket, ZohoSyncState
from .sync import reconcile, sync_one
from .zoho import DeskConfig, SyncFailure, subject_prefix, ticket_payload


class ZohoQueueTests(TestCase):
    def setUp(self):
        self.config = DeskConfig("1", "2", "test-client", "test-secret", "test-refresh")
        self.user = get_user_model().objects.create_user(email="zoho-sync@example.test", first_name="Demo")
        self.ticket = SupportTicket.objects.create(customer=self.user, request_key=uuid4(), subject="Synthetic report",
                                                    summary="Synthetic <text>\nSecond line.", zoho_sync_state=ZohoSyncState.QUEUED)

    @patch("support_tickets.sync.post_ticket", return_value=("123", "12"))
    def test_success_persists_mapping_and_does_not_repost(self, post):
        self.assertEqual(sync_one(self.config)[1], ZohoSyncState.SYNCED)
        self.assertIsNone(sync_one(self.config))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.zoho_ticket_id, "123")
        post.assert_called_once()

    @patch("support_tickets.sync.post_ticket", side_effect=SyncFailure("ticket_timeout", uncertain=True))
    def test_ambiguous_remote_create_is_not_retried(self, post):
        self.assertEqual(sync_one(self.config)[1], ZohoSyncState.UNCERTAIN)
        self.assertIsNone(sync_one(self.config))
        self.ticket.refresh_from_db()
        self.assertIsNone(self.ticket.zoho_ticket_id)
        post.assert_called_once()

    @patch("support_tickets.sync.post_ticket", side_effect=SyncFailure("ticket_http_400"))
    def test_definite_rejection_keeps_local_ticket_and_stops(self, post):
        self.assertEqual(sync_one(self.config)[1], ZohoSyncState.FAILED)
        self.assertIsNone(sync_one(self.config))
        self.assertTrue(SupportTicket.objects.filter(pk=self.ticket.pk).exists())
        post.assert_called_once()

    @patch("support_tickets.sync.read_ticket")
    def test_reconcile_requires_exact_reference_and_department(self, read):
        SupportTicket.objects.filter(pk=self.ticket.pk).update(zoho_sync_state=ZohoSyncState.UNCERTAIN)
        read.return_value={"id": "123", "departmentId": "99", "subject": subject_prefix(self.ticket)+"Report"}
        with self.assertRaises(SyncFailure):
            reconcile(self.config,self.ticket.pk,"123")
        read.return_value["departmentId"]="2"
        self.assertEqual(reconcile(self.config,self.ticket.pk,"123"),self.ticket.reference)
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.zoho_ticket_id,"123")

    def test_payload_has_reviewed_fields_and_never_emails_synthetic_account(self):
        payload=ticket_payload(self.config,self.ticket)
        self.assertEqual(set(payload),{"departmentId","subject","description","contact"})
        self.assertNotIn("email",payload["contact"])
        self.assertIn("&lt;text&gt;",payload["description"])


class ZohoStatusTests(TestCase):
    def setUp(self):
        self.config = DeskConfig("1", "2", "test-client", "test-secret", "test-refresh")
        self.user = get_user_model().objects.create_user(email="zoho-status@example.test")
        self.ticket = SupportTicket.objects.create(customer=self.user, request_key=uuid4(), subject="Status",
                                                    summary="Synthetic", zoho_sync_state=ZohoSyncState.SYNCED,
                                                    zoho_ticket_id="123")

    @patch("support_tickets.status_sync.read_ticket")
    @patch("support_tickets.status_sync.access_token", return_value="demo")
    def test_close_hides_from_open_api_and_reopen_restores_ticket(self, token, read):
        from .status_sync import StatusPoller
        self.client.force_login(self.user)
        poller = StatusPoller(self.config)
        remote = {"id": "123", "departmentId": "2", "status": "Completed", "statusType": "Closed"}
        read.return_value = remote
        self.assertEqual(poller.poll_one(), (self.ticket.reference, "closed"))
        self.assertEqual(self.client.get("/api/support/tickets/").json()["tickets"], [])
        remote.update(status="Open", statusType="Open")
        self.assertEqual(poller.poll_one(), (self.ticket.reference, "open"))
        self.assertEqual(len(self.client.get("/api/support/tickets/").json()["tickets"]), 1)
        token.assert_called_once()
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.zoho_sync_state, ZohoSyncState.SYNCED)

    @patch("support_tickets.status_sync.read_ticket")
    @patch("support_tickets.status_sync.access_token", return_value="demo")
    def test_unknown_error_and_wrong_department_preserve_local_status(self, _token, read):
        from .status_sync import StatusPoller
        poller = StatusPoller(self.config)
        read.return_value = {"id": "123", "departmentId": "2", "status": "Unknown"}
        self.assertIsNone(poller.poll_one())
        read.return_value.update(statusType="Closed", departmentId="3")
        with self.assertRaises(SyncFailure):
            poller.poll_one()
        read.side_effect = SyncFailure("read_http_429")
        with self.assertRaises(SyncFailure):
            poller.poll_one()
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, "open")

    @patch("support_tickets.status_sync.read_ticket")
    @patch("support_tickets.status_sync.access_token", return_value="demo")
    def test_unlinked_ticket_is_not_polled(self, token, read):
        from .status_sync import StatusPoller
        SupportTicket.objects.filter(pk=self.ticket.pk).update(
            zoho_ticket_id=None, zoho_sync_state=ZohoSyncState.LOCAL,
        )
        self.assertIsNone(StatusPoller(self.config).poll_one())
        token.assert_not_called()
        read.assert_not_called()
