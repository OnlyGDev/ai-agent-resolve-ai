from django.core.management.base import BaseCommand

from support_chat.guest import prune_expired


class Command(BaseCommand):
    help = "Delete expired guest chat transcripts and rate buckets; keep submitted support tickets."

    def handle(self, *args, **options):
        chats = buckets = 0
        while True:
            found_chats, found_buckets = prune_expired(batch_size=200)
            chats += found_chats
            buckets += found_buckets
            if not (found_chats or found_buckets):
                break
        self.stdout.write(f"Removed {chats} expired guest chats and {buckets} expired quota buckets.")
