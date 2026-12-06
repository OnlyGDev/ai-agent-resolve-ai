from time import sleep

from django.core.management.base import BaseCommand, CommandError

from support_tickets.resolution import load_config, run_once
from support_tickets.zoho import SyncFailure


class Command(BaseCommand):
    help = "Send one resolution email, then close the linked Zoho ticket; disabled by default."

    def add_arguments(self, parser):
        selector = parser.add_mutually_exclusive_group(required=True)
        selector.add_argument("--task", help="Check only this linked ClickUp task.")
        selector.add_argument("--watch", action="store_true", help="Poll eligible linked tasks continuously.")

    def handle(self, *args, **options):
        try:
            conf = load_config()
        except SyncFailure as exc:
            raise CommandError(exc.code) from None
        while True:
            outcome = run_once(conf, options["task"])
            if outcome:
                self.stdout.write(f"Resolution state: {outcome}")
            if not options["watch"]:
                return
            sleep(5 if outcome else 20)
