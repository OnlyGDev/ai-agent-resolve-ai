"""Enqueue only reviewed tickets, and only after their database commit."""
import logging

from django.conf import settings
from django.db import transaction

log = logging.getLogger(__name__)


def enqueue_after_commit(ticket_id):
    if not settings.SUPPORT_TICKET_CELERY_ENABLED:
        return
    transaction.on_commit(lambda: publish_ticket(str(ticket_id)), robust=True)


def publish_ticket(ticket_id):
    from kombu.exceptions import OperationalError
    from .tasks import deliver_reviewed_ticket

    try:
        deliver_reviewed_ticket.apply_async(args=[ticket_id], retry=False)
    except (OperationalError, OSError):
        # The durable PostgreSQL row still says queued; recover that specific
        # confirmed ticket through the targeted command, not a blind replay.
        log.warning("Ticket broker unavailable; reviewed ticket %s remains queued", ticket_id)
