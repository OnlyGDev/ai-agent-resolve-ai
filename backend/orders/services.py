import hashlib
import json
import re
from uuid import UUID

from django.contrib.auth import get_user_model
from django.db import transaction

from accounts.models import Address
from catalog.models import ProductVariant
from shipping.services import start_tracking

from .models import Order, OrderItem

MAX_LINES = 20
MAX_QUANTITY = 20
MAX_TOTAL = 10**15
ADDRESS_FIELDS = ("recipient", "line1", "line2", "city", "region", "postal_code", "country_code")


class CheckoutError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


def parse_checkout(payload, key_header):
    if not isinstance(payload, dict) or set(payload) != {"address_id", "items", "expected_total_minor"}:
        raise CheckoutError("Checkout requires an address, items, and the displayed total.")
    try:
        key = UUID(key_header)
        address_id = UUID(payload["address_id"])
    except (ValueError, TypeError, AttributeError):
        raise CheckoutError("A valid saved address and checkout key are required.") from None
    if key.version != 4:
        raise CheckoutError("A valid checkout key is required.")
    expected = payload["expected_total_minor"]
    if type(expected) is not int or not 0 <= expected <= MAX_TOTAL:
        raise CheckoutError("The displayed total is invalid.")
    items = payload["items"]
    if not isinstance(items, list) or not 1 <= len(items) <= MAX_LINES:
        raise CheckoutError("Add between 1 and 20 products to your bag.")
    quantities = {}
    for item in items:
        if not isinstance(item, dict) or set(item) != {"slug", "quantity"}:
            raise CheckoutError("Each item needs a product and quantity.")
        slug, qty = item["slug"], item["quantity"]
        if not isinstance(slug, str) or not re.fullmatch(r"[a-z0-9_-]{1,50}", slug):
            raise CheckoutError("A product in your bag is invalid.")
        if slug in quantities or type(qty) is not int or not 1 <= qty <= MAX_QUANTITY:
            raise CheckoutError("Choose 1 to 20 units of each product.")
        quantities[slug] = qty
    fingerprint = hashlib.sha256(json.dumps([str(address_id), sorted(quantities.items()), expected], separators=(",", ":")).encode()).hexdigest()
    return key, address_id, expected, quantities, fingerprint


@transaction.atomic
def place_demo_order(customer, key, address_id, expected, quantities, fingerprint):
    # Same lock as saved-address writes: orders see a consistent address, and
    # repeat requests for this customer serialize before checking their key.
    get_user_model().objects.select_for_update().only("pk").get(pk=customer.pk)
    prior = Order.objects.filter(customer=customer, idempotency_key=key).first()
    if prior is not None:
        if prior.request_fingerprint != fingerprint:
            raise CheckoutError("That checkout key was already used for different details.", 409)
        return prior, False

    address = Address.objects.filter(pk=address_id, user=customer).first()
    if address is None:
        raise CheckoutError("Saved address not found. Choose one of your own addresses.", 404)

    variants = list(ProductVariant.objects
        .filter(product__slug__in=quantities, product__is_active=True, product__category__is_active=True,
                is_default=True, is_active=True)
        .select_related("product")
        .order_by("pk")
        .select_for_update(of=("self",)))
    if len(variants) != len(quantities):
        raise CheckoutError("Some products are no longer available. Review your bag.", 409)
    total = 0
    for variant in variants:
        quantity = quantities[variant.product.slug]
        if variant.stock < quantity:
            raise CheckoutError(f"Not enough stock for {variant.product.name}. Reduce the quantity and try again.", 409)
        if variant.currency != "USD":
            raise CheckoutError("A product has an unsupported currency. Review your bag.", 409)
        total += variant.price_minor * quantity

    if total != expected:
        raise CheckoutError("The total changed. Review the current prices before placing the order.", 409)

    order = Order.objects.create(
        customer=customer, idempotency_key=key, request_fingerprint=fingerprint,
        address_snapshot={field: getattr(address, field) for field in ADDRESS_FIELDS},
        currency="USD", subtotal_minor=total, shipping_minor=0, total_minor=total,
    )
    rows = []
    for variant in variants:
        product = variant.product
        quantity = quantities[product.slug]
        rows.append(OrderItem(order=order, variant=variant, name=product.name, sku=variant.sku,
            image_url=product.image_url, unit_price_minor=variant.price_minor, quantity=quantity))
        variant.stock -= quantity
    OrderItem.objects.bulk_create(rows)
    ProductVariant.objects.bulk_update(variants, ["stock"])
    start_tracking(order)
    return order, True
