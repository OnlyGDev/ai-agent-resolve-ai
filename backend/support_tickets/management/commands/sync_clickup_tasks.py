from collections import Counter
from time import sleep

from django.core.management.base import BaseCommand, CommandError

from support_tickets.clickup import config, deliver_one, discover
from support_tickets.zoho import SyncFailure


class Command(BaseCommand):
    help = "Poll one Zoho department and create one internal ClickUp task per newly discovered ticket."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Poll every two minutes (disabled unless configured).")

    def handle(self, *args, **options):
        try:
            bridge = config()
        except SyncFailure as exc:
            raise CommandError(exc.code) from None
        while True:
            try:
                observed = discover(bridge)
                counts = Counter()
                for _ in range(25):
                    if (state := deliver_one(bridge)) is None:
                        break
                    counts[state] += 1
                self.stdout.write(f"Observed {observed} eligible tickets; delivery results: {dict(counts)}")
            except SyncFailure as exc:
                if not options["watch"]:
                    raise CommandError(exc.code) from None
                self.stderr.write(f"ClickUp bridge check stopped for this cycle: {exc.code}")
            if not options["watch"]:
                return
            sleep(120)
