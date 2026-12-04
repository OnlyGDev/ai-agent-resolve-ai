from datetime import timedelta

from django.utils import timezone

from .models import EventKind, Shipment, TrackingEvent


def start_tracking(order):
    shipment = Shipment.objects.create(order=order, expected_at=order.created_at + timedelta(days=5))
    TrackingEvent.objects.create(shipment=shipment, kind=EventKind.PLACED, occurred_at=order.created_at)
    return shipment


def tracking_status(shipment, last_kind=None, *, now=None):
    if shipment is None:
        return {"state": "unavailable", "label": "Not available", "is_delayed": False, "expected_at": None}
    kind = last_kind or EventKind.PLACED
    late = kind not in (EventKind.DELIVERED, EventKind.CANCELLED) and shipment.expected_at < (now or timezone.now())
    return {
        "state": "delayed" if late else kind,
        "label": "Delayed" if late else dict(EventKind.choices).get(kind, "Awaiting update"),
        "is_delayed": late,
        "expected_at": shipment.expected_at.isoformat(),
    }
