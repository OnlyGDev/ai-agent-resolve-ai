from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings

from support_chat.models import ChatConversation
from .dispatch import enqueue_after_commit
from .models import SupportTicket, TicketCategory, ZohoSyncState
from .services import submit_reviewed_ticket


@override_settings(SUPPORT_TICKET_CELERY_ENABLED=True)
class DispatchTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(email="celery-test@example.test")
        self.chat = ChatConversation.objects.create(customer=self.user, start_key=uuid4())
        self.key = uuid4()
        self.fields = {"subject": "Test login", "summary": "The login page is blank.", "category": TicketCategory.OTHER}

    @patch("support_tickets.dispatch.publish_ticket")
    def test_only_new_reviewed_tickets_dispatch_after_commit(self, publish):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            ticket, created = submit_reviewed_ticket(self.chat.pk,self.user,self.key,self.fields,sync=True)
            self.assertTrue(created)
            self.assertEqual(ticket.zoho_sync_state, ZohoSyncState.QUEUED)
            publish.assert_not_called()
        self.assertEqual(len(callbacks), 1)
        publish.assert_called_once_with(str(ticket.pk))
        with self.captureOnCommitCallbacks(execute=True) as replay:
            _, created = submit_reviewed_ticket(self.chat.pk,self.user,self.key,self.fields,sync=True)
            self.assertFalse(created)
        self.assertFalse(replay)

    @override_settings(SUPPORT_TICKET_CELERY_ENABLED=False)
    @patch("support_tickets.dispatch.publish_ticket")
    def test_dispatch_disabled_does_not_publish(self, publish):
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            enqueue_after_commit(uuid4())
        self.assertFalse(callbacks)
        publish.assert_not_called()

    @override_settings(ZOHO_DESK_ENABLED=True, CLICKUP_ENABLED=True)
    @patch("support_tickets.tasks.clickup.deliver_one")
    @patch("support_tickets.tasks.clickup.stage_known_ticket",return_value=True)
    @patch("support_tickets.tasks.clickup.config")
    @patch("support_tickets.tasks.sync_one")
    def test_targeted_task_does_not_resend_existing_zoho_ticket(self, sync, config, stage, deliver):
        from .tasks import deliver_reviewed_ticket
        ticket = SupportTicket.objects.create(customer=self.user,request_key=uuid4(),zoho_sync_state=ZohoSyncState.SYNCED,
                                             zoho_ticket_id="101",**self.fields)
        deliver_reviewed_ticket.run(str(ticket.pk))
        sync.assert_not_called()
        stage.assert_called_once_with(config.return_value,"101")
        deliver.assert_called_once_with(config.return_value,zoho_id="101")

    @override_settings(ZOHO_DESK_ENABLED=True, CLICKUP_ENABLED=True)
    @patch("support_tickets.tasks.clickup.deliver_one")
    @patch("support_tickets.tasks.sync_one")
    def test_unapproved_local_and_uncertain_tickets_are_not_sent(self, sync, deliver):
        from .tasks import deliver_reviewed_ticket
        for state in (ZohoSyncState.LOCAL,ZohoSyncState.UNCERTAIN):
            ticket=SupportTicket.objects.create(customer=self.user,request_key=uuid4(),zoho_sync_state=state,**self.fields)
            deliver_reviewed_ticket.run(str(ticket.pk))
        sync.assert_not_called()
        deliver.assert_not_called()
