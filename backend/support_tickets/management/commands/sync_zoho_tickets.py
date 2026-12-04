from time import monotonic, sleep
from uuid import UUID

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from support_tickets.models import SupportTicket, ZohoSyncState
from support_tickets.sync import reconcile, sync_one
from support_tickets.status_sync import StatusPoller
from support_tickets.zoho import SyncFailure, load_config


class Command(BaseCommand):
    help = "Send confirmed tickets and mirror Zoho Desk status in watch mode."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Check for queued tickets every few seconds.")
        parser.add_argument("--ticket", type=UUID, help="Process only this queued local ticket UUID.")
        parser.add_argument("--retry-failed", type=UUID, help="Explicitly requeue an operator-reviewed rejected write.")
        parser.add_argument("--reconcile", type=UUID, help="Match an uncertain ticket to an existing Zoho ticket.")
        parser.add_argument("--remote-id", help="Zoho ticket ID to verify during reconciliation.")

    def handle(self, *args, **options):
        if not settings.ZOHO_DESK_ENABLED:
            raise CommandError("Zoho Desk sync is disabled.")
        try:
            config = load_config()
            if options["remote_id"] and not options["reconcile"]:
                raise CommandError("--remote-id requires --reconcile.")
            if options["reconcile"]:
                if not options["remote_id"]:
                    raise CommandError("--reconcile requires --remote-id.")
                self.stdout.write(reconcile(config, options["reconcile"], options["remote_id"]) + " synced.")
                return
            if options["retry_failed"]:
                changed = SupportTicket.objects.filter(pk=options["retry_failed"], zoho_sync_state=ZohoSyncState.FAILED,
                                                       zoho_ticket_id__isnull=True).update(zoho_sync_state=ZohoSyncState.QUEUED)
                if changed != 1:
                    raise CommandError("Only an explicitly failed, unsynced ticket can be retried.")
                options["ticket"] = options["retry_failed"]
            poller = StatusPoller(config)
            next_check = 0
            while True:
                outcome = sync_one(config, ticket_id=options["ticket"])
                if outcome:
                    reference, state, detail = outcome
                    self.stdout.write(f"{reference}: {state} {detail}".rstrip())
                    self.stdout.flush()
                if not options["watch"] or options["ticket"]:
                    return
                if monotonic() >= next_check:
                    # Poll at most one linked ticket each cycle, independently of the outbox.
                    try:
                        changed = poller.poll_one()
                        if changed:
                            reference, status = changed
                            self.stdout.write(f"{reference}: Zoho status is now {status}.")
                    except SyncFailure as exc:
                        self.stderr.write(f"Zoho status check: {exc.code}")
                        self.stderr.flush()
                        next_check = monotonic() + 120
                    else:
                        next_check = monotonic() + 30
                sleep(1 if outcome else 3)
        except SyncFailure as exc:
            raise CommandError(exc.code) from None
