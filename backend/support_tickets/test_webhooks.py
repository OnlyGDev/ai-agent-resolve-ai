from dataclasses import replace
import hashlib
import hmac
import json
from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from kombu.exceptions import OperationalError

from .clickup import Bridge
from .models import ClickUpHandoff, HandoffState, ResolutionState
from .resolution import ResolutionConfig
from .zoho import DeskConfig, SyncFailure

SECRET = "mock-webhook-secret"
WEBHOOK = "mock-webhook-id"
TASK = "testTask123"


@override_settings(CLICKUP_WEBHOOK_SECRET=SECRET, CLICKUP_RESOLUTION_WEBHOOK_ID=WEBHOOK,
                   CLICKUP_RESOLUTION_WEBHOOK_ENABLED=True, RESOLUTION_SYNC_ENABLED=True,
                   SUPPORT_TICKET_CELERY_ENABLED=True)
class ClickUpWebhookTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)
        self.conf = ResolutionConfig(Bridge(DeskConfig("10","20","","",""),"30","",timezone.now()),
                                     timezone.now()-timedelta(hours=1),"closed","Closed","support@example.com")
        self.row = ClickUpHandoff.objects.create(
            zoho_id="101", destination=self.conf.bridge.destination, clickup_task_id=TASK,
            source_created_at=timezone.now(), state=HandoffState.COMPLETE,
        )
        self.payload = {"webhook_id":WEBHOOK,"event":"taskStatusUpdated","task_id":TASK,
                        "history_items":[{"field":"status","parent_id":"30","before":{"status":"open","type":"open"},
                                          "after":{"status":"Closed","type":"closed"}}]}
        for name, obj in {
            "conf_mock":patch("support_tickets.webhooks.resolution.load_config",return_value=self.conf),
            "publish":patch("support_tickets.webhooks.deliver_clickup_resolution.apply_async"),
        }.items():
            self.addCleanup(obj.stop)
            setattr(self,name,obj.start())

    def post(self, payload=None, secret=SECRET, sig=None, body=None):
        if body is None: body=json.dumps(payload if payload is not None else self.payload).encode()
        if sig is None: sig=hmac.new(secret.encode(),body,hashlib.sha256).hexdigest()
        return self.client.post(reverse("clickup-resolution-webhook"),body,content_type="application/json",
                                HTTP_X_SIGNATURE=sig)

    def test_signed_closed_event_queues_only_the_task_id(self):
        self.assertEqual(self.post().status_code,202)
        self.publish.assert_called_once_with(args=[TASK],retry=False)

    def test_bad_signature_is_rejected_before_configuration_or_publish(self):
        self.assertEqual(self.post(secret="incorrect").status_code,403)
        self.conf_mock.assert_not_called()
        self.publish.assert_not_called()

    def test_new_task_old_ticket_unlinked_task_and_other_list_are_ignored(self):
        item=self.payload["history_items"][0]
        for change in ({"before":None},{"parent_id":"31"},{"after":{"status":"Cancelled","type":"closed"}}):
            self.assertEqual(self.post({**self.payload,"history_items":[{**item,**change}]}).status_code,204)
        self.assertEqual(self.post({**self.payload,"task_id":"unlinked"}).status_code,204)
        self.row.source_created_at=self.conf.start_at-timedelta(seconds=1)
        self.row.save(update_fields=["source_created_at"])
        self.assertEqual(self.post().status_code,204)
        self.publish.assert_not_called()

    def test_single_task_allowlist_ignores_other_linked_tasks(self):
        self.conf_mock.return_value = replace(self.conf, only_task_id="approvedTest", only_recipient="owner@example.com")
        self.assertEqual(self.post().status_code,204)
        self.publish.assert_not_called()

    def test_wrong_webhook_rejected_and_broker_failure_is_not_acknowledged(self):
        self.assertEqual(self.post({**self.payload,"webhook_id":"other"}).status_code,403)
        self.publish.side_effect=OperationalError("offline")
        self.assertEqual(self.post().status_code,503)

    @override_settings(RESOLUTION_SYNC_ENABLED=False)
    def test_registered_but_paused_hook_authenticates_without_publishing(self):
        self.assertEqual(self.post().status_code,204)
        self.assertEqual(self.post(secret="incorrect").status_code,403)
        self.publish.assert_not_called()
        self.conf_mock.assert_not_called()

    @override_settings(CLICKUP_RESOLUTION_WEBHOOK_ENABLED=False)
    def test_disabled_returns_404_without_network(self):
        self.assertEqual(self.post().status_code,404)
        self.publish.assert_not_called()

    @patch("support_tickets.resolution.run_once")
    @patch("support_tickets.resolution.load_config")
    def test_job_does_not_retry_after_an_uncertain_write(self, load, run):
        from .tasks import deliver_clickup_resolution
        load.return_value=self.conf
        def outcome(*args,**kwargs):
            ClickUpHandoff.objects.filter(pk=self.row.pk).update(resolution_state=ResolutionState.REVIEW)
            return ResolutionState.REVIEW
        run.side_effect=outcome
        deliver_clickup_resolution.run(TASK)
        deliver_clickup_resolution.run(TASK)
        run.assert_called_once_with(self.conf,TASK,bypass_initial_interval=True)
