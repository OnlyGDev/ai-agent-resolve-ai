from django.db import models


class Shipment(models.Model):
    order = models.OneToOneField("orders.Order", on_delete=models.CASCADE, related_name="shipment")
    expected_at = models.DateTimeField()

    def __str__(self):
        return f"Demo tracking for {self.order_id}"


class EventKind(models.TextChoices):
    PLACED = "placed", "Order placed"
    PREPARING = "preparing", "Preparing your order"
    SHIPPED = "shipped", "Dispatched"
    OUT_FOR_DELIVERY = "out_for_delivery", "Out for delivery"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"


class TrackingEvent(models.Model):
    shipment = models.ForeignKey(Shipment, on_delete=models.CASCADE, related_name="events")
    kind = models.CharField(max_length=20, choices=EventKind.choices)
    occurred_at = models.DateTimeField()

    class Meta:
        ordering = ("occurred_at", "id")
        indexes = [models.Index(fields=("shipment", "-occurred_at", "-id"), name="shipping_recent_event")]
