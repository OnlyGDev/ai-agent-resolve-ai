from datetime import timedelta
from uuid import NAMESPACE_URL, uuid5

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.db.models import OuterRef, Q, Subquery, Sum
from django.http import JsonResponse
from django.utils import timezone

from accounts.policies import access_error
from accounts.models import Address
from catalog.models import ProductVariant
from core.http import ProtectedAPIView, UncachedAPIView, fail
from shipping.models import EventKind, Shipment, TrackingEvent
from shipping.services import tracking_status

from ..models import Order, OrderItem
from ..services import ADDRESS_FIELDS


def demo_scenario_enabled():
    cfg = connection.settings_dict
    return (settings.DEBUG and connection.vendor == "postgresql" and cfg["NAME"] == "resolve_ai_dev"
            and cfg["HOST"] in ("127.0.0.1", "localhost", "::1") and str(cfg["PORT"] or "5432") == "5432")


class OrderHistoryAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request):
        denied = access_error(request)
        if denied is not None:
            return denied
        latest = TrackingEvent.objects.filter(shipment__order=OuterRef("pk")).order_by("-occurred_at", "-pk").values("kind")[:1]
        queryset = (Order.objects.filter(customer=request.user).select_related("shipment")
            .annotate(total_items=Sum("items__quantity", default=0), last_kind=Subquery(latest))
            .order_by("-created_at", "-id"))
        status = request.GET.get("status", "all")
        if status == "processing":
            queryset = queryset.filter(shipment__isnull=False).filter(
                Q(last_kind__isnull=True) | Q(last_kind__in=(EventKind.PLACED, EventKind.PREPARING)))
        elif status == "in_transit":
            queryset = queryset.filter(last_kind__in=(EventKind.SHIPPED, EventKind.OUT_FOR_DELIVERY))
        elif status in (EventKind.DELIVERED, EventKind.CANCELLED):
            queryset = queryset.filter(last_kind=status)
        elif status != "all":
            return fail("Choose a valid order status.", 400)
        paginator = Paginator(queryset, 20)
        page = paginator.get_page(request.GET.get("page", 1))
        now = timezone.now()
        return JsonResponse({
            "orders": [{
                "id": str(order.pk), "created_at": order.created_at.isoformat(), "currency": order.currency,
                "total_minor": order.total_minor, "item_count": order.total_items,
                "tracking": tracking_status(getattr(order, "shipment", None), order.last_kind, now=now),
            } for order in page.object_list],
            "page": page.number, "pages": paginator.num_pages, "total": paginator.count,
            "demo_scenario_available": demo_scenario_enabled(),
        })


class OrderTrackingAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request, order_id):
        denied = access_error(request)
        if denied is not None:
            return denied
        order = Order.objects.select_related("shipment").filter(pk=order_id, customer=request.user).first()
        if order is None:
            return fail("Order not found.", 404)
        shipment = getattr(order, "shipment", None)
        events = list(shipment.events.all()) if shipment is not None else []
        return JsonResponse({
            "order_id": str(order.pk), "demo": True,
            "tracking": tracking_status(shipment, events[-1].kind if events else None),
            "events": [{
                "kind": event.kind, "label": event.get_kind_display(), "occurred_at": event.occurred_at.isoformat(),
            } for event in events],
        })


class DelayedOrderExampleAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request):
        denied = access_error(request)
        if denied is not None:
            return denied
        if not demo_scenario_enabled():
            return fail("Not found.", 404)
        with transaction.atomic():
            get_user_model().objects.select_for_update().only("pk").get(pk=request.user.pk)
            key = uuid5(NAMESPACE_URL, f"resolve-ai:local-delayed-scenario:{request.user.pk}")
            existing = Order.objects.filter(customer=request.user, idempotency_key=key).first()
            if existing is not None:
                return JsonResponse({"order_id": str(existing.pk)}, status=200)
            address = Address.objects.filter(user=request.user).first()
            if address is None:
                return fail("Add a saved test address before creating the delayed example.", 409)
            variant = (ProductVariant.objects.filter(product__slug="lamp", is_default=True, is_active=True, currency="USD")
                .select_related("product").first())
            if variant is None:
                return fail("The sample catalog isn’t loaded yet.", 409)
            now = timezone.now()
            placed_at = now - timedelta(days=7)
            order = Order.objects.create(customer=request.user, idempotency_key=key, request_fingerprint="local-delayed-scenario",
                address_snapshot={field: getattr(address, field) for field in ADDRESS_FIELDS}, currency="USD",
                subtotal_minor=variant.price_minor, shipping_minor=0, total_minor=variant.price_minor)
            Order.objects.filter(pk=order.pk).update(created_at=placed_at)
            OrderItem.objects.create(order=order, variant=variant, name=variant.product.name, sku=variant.sku,
                image_url=variant.product.image_url, unit_price_minor=variant.price_minor, quantity=1)
            shipment = Shipment.objects.create(order=order, expected_at=now - timedelta(days=2))
            TrackingEvent.objects.bulk_create([
                TrackingEvent(shipment=shipment, kind=EventKind.PLACED, occurred_at=placed_at),
                TrackingEvent(shipment=shipment, kind=EventKind.PREPARING, occurred_at=now - timedelta(days=6)),
                TrackingEvent(shipment=shipment, kind=EventKind.SHIPPED, occurred_at=now - timedelta(days=4)),
            ])
        return JsonResponse({"order_id": str(order.pk)}, status=201)
