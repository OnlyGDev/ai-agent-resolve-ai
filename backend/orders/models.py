from uuid import uuid4

from django.conf import settings
from django.db import models


class Order(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    customer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="orders")
    idempotency_key = models.UUIDField(editable=False)
    request_fingerprint = models.CharField(max_length=64, editable=False)
    address_snapshot = models.JSONField()
    currency = models.CharField(max_length=3, default="USD")
    subtotal_minor = models.PositiveBigIntegerField()
    shipping_minor = models.PositiveBigIntegerField(default=0)
    total_minor = models.PositiveBigIntegerField()
    status = models.CharField(max_length=16, default="placed")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=("customer", "idempotency_key"), name="orders_unique_customer_key"),
            models.CheckConstraint(condition=models.Q(total_minor=models.F("subtotal_minor") + models.F("shipping_minor")), name="orders_total_matches_components"),
        ]

    def __str__(self):
        return f"Demo order {self.pk}"


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name="items")
    variant = models.ForeignKey("catalog.ProductVariant", on_delete=models.PROTECT)
    name = models.CharField(max_length=120)
    sku = models.CharField(max_length=60)
    image_url = models.CharField(max_length=200)
    unit_price_minor = models.PositiveIntegerField()
    quantity = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ("id",)
        constraints = [models.CheckConstraint(condition=models.Q(quantity__gte=1, quantity__lte=20), name="orders_item_quantity_range")]
