from datetime import datetime, time, timedelta
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Count, IntegerField, OuterRef, Q, Subquery, Sum
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from catalog.models import ProductVariant
from orders.models import Order, OrderItem
from shipping.models import EventKind, TrackingEvent
from support_tickets.models import SupportTicket, TicketStatus, ZohoSyncState

PERIODS = {
    "today": "Today", "yesterday": "Yesterday", "last_2_days": "Last 2 days",
    "last_7_days": "Last 7 days", "last_14_days": "Last 14 days",
    "last_30_days": "Last 30 days", "this_month": "This month",
}
ACTIVE = (TicketStatus.OPEN, TicketStatus.IN_PROGRESS)
ZOHO_HOSTS = {"desk.zoho.com", "desk.zoho.eu", "desk.zoho.in", "desk.zoho.com.au",
              "desk.zoho.jp", "desk.zohocloud.ca", "desk.zoho.sa", "desk.zoho.com.cn"}


def calendar_window(period, now):
    zone = ZoneInfo(settings.STAFF_OPERATIONS_TIME_ZONE)
    today = now.astimezone(zone).date()
    start = end = today
    if period == "yesterday":
        start = end = today - timedelta(days=1)
    elif period == "this_month":
        start = today.replace(day=1)
    elif period.startswith("last_"):
        start -= timedelta(days=int(period.split("_")[1]) - 1)
    return (start, end, zone, datetime.combine(start, time.min, zone),
            min(now, datetime.combine(end + timedelta(days=1), time.min, zone)))


def orders_with_status():
    latest = TrackingEvent.objects.filter(shipment__order_id=OuterRef("pk")).order_by("-occurred_at", "-pk")
    return Order.objects.annotate(latest_kind=Subquery(latest.values("kind")[:1]))


def sales(period, now):
    start, end, zone, first, stop = calendar_window(period, now)
    placed = orders_with_status().filter(created_at__gte=first, created_at__lt=stop)
    counted = placed.exclude(status__in=("cancelled", "canceled")).filter(
        Q(latest_kind__isnull=True) | ~Q(latest_kind=EventKind.CANCELLED))
    amounts = {"orders": Count("pk"), "items": Sum("subtotal_minor", default=0),
               "shipping": Sum("shipping_minor", default=0), "gross": Sum("total_minor", default=0)}
    totals = list(counted.values("currency").annotate(**amounts).order_by("currency"))
    daily = list(counted.annotate(day=TruncDate("created_at", tzinfo=zone)).values("day", "currency")
                 .annotate(gross=Sum("total_minor"), orders=Count("pk")).order_by("day", "currency"))
    cancelled = placed.count() - sum(row["orders"] for row in totals)
    return {"period": period, "label": PERIODS[period], "start": start.isoformat(),
            "end": end.isoformat(), "timezone": zone.key, "currencies": totals,
            "daily": daily, "orders": sum(row["orders"] for row in totals), "cancelled": cancelled}


def zoho_link(ticket):
    # Use the actual portal's verified ticket URL pattern, not a guessed URL.
    template = settings.STAFF_ZOHO_TICKET_URL_TEMPLATE
    if (ticket.zoho_sync_state != ZohoSyncState.SYNCED or not str(ticket.zoho_ticket_id or "").isdigit()
            or template.count("{ticket_id}") != 1):
        return None
    raw = template.replace("{ticket_id}", ticket.zoho_ticket_id)
    try:
        url = urlsplit(raw)
        if (url.scheme != "https" or url.netloc not in ZOHO_HOSTS
                or any(ch.isspace() or ch in "\\{}" for ch in raw)):
            return None
    except ValueError:
        return None
    return raw


def ticket_row(ticket, include_summary=False):
    row = {"id": str(ticket.pk), "reference": ticket.reference, "subject": ticket.subject,
           "status": ticket.get_status_display(), "updated_at": ticket.updated_at,
           "sync": ticket.get_zoho_sync_state_display(), "zoho_url": zoho_link(ticket)}
    if include_summary:
        row["summary"] = ticket.summary
    return row


def order_row(order, now):
    shipment = getattr(order, "shipment", None)
    kind = order.latest_kind
    if order.status in {"cancelled", "canceled"}:
        kind = EventKind.CANCELLED
    late = shipment and shipment.expected_at < now and kind not in (EventKind.DELIVERED, EventKind.CANCELLED)
    return {"id": str(order.pk), "reference": str(order.pk)[:8].upper(), "created_at": order.created_at,
            "status": "Delayed" if late else dict(EventKind.choices).get(kind, "Order placed"),
            "expected_at": shipment.expected_at if shipment else None, "currency": order.currency,
            "gross": order.total_minor, "items": order.subtotal_minor, "shipping": order.shipping_minor}


def ticket_list():
    tickets = SupportTicket.objects.filter(status__in=ACTIVE).order_by("-updated_at", "-pk")
    return {"count": tickets.count(), "rows": [ticket_row(t) for t in tickets[:20]]}


def attention(now):
    delayed = orders_with_status().filter(shipment__expected_at__lt=now).exclude(
        status__in=("cancelled", "canceled")).filter(
        Q(latest_kind__isnull=True) | ~Q(latest_kind__in=(EventKind.DELIVERED, EventKind.CANCELLED))
    ).select_related("shipment")
    tickets = ticket_list()
    return {"delayed_count": delayed.count(), "open_count": tickets["count"],
            "orders": [order_row(o, now) for o in delayed.order_by("shipment__expected_at", "pk")[:10]],
            "tickets": tickets["rows"]}


LOW_STOCK = 3


def stock_report(now=None):
    now = now or timezone.now()
    start, end, zone, first, stop = calendar_window("last_14_days", now)
    orders = orders_with_status().filter(created_at__gte=first, created_at__lt=stop).exclude(
        status__in=("cancelled", "canceled")).filter(
        Q(latest_kind__isnull=True) | ~Q(latest_kind=EventKind.CANCELLED))
    demand = (OrderItem.objects.filter(variant_id=OuterRef("pk"), order_id__in=orders.values("pk"))
              .order_by().values("variant_id").annotate(units=Sum("quantity")).values("units")[:1])
    variants = ProductVariant.objects.filter(
        is_active=True, product__is_active=True, product__category__is_active=True)
    counts = variants.aggregate(total=Count("pk"), out=Count("pk", filter=Q(stock=0)),
                                low=Count("pk", filter=Q(stock__gte=1, stock__lte=LOW_STOCK)))

    def rows(query, limit):
        return [
            {"sku": v.sku, "product": v.product.name, "category": v.product.category.name,
             "stock": v.stock, "units_ordered": v.units,
             "status": "Out of stock" if not v.stock else ("Low stock" if v.stock <= LOW_STOCK else "In stock")}
            for v in query.select_related("product__category").annotate(
                units=Coalesce(Subquery(demand, output_field=IntegerField()), 0))
                .order_by("-units", "stock", "sku")[:limit]
        ]
    return {"counts": counts, "threshold": LOW_STOCK, "start": start.isoformat(),
            "end": end.isoformat(), "timezone": zone.key,
            "restock": rows(variants.filter(stock__lte=LOW_STOCK), 25),
            "popular": rows(variants, 10)}


def dashboard(period, now=None):
    now = now or timezone.now()
    recent = orders_with_status().select_related("shipment").order_by("-created_at", "-pk")[:20]
    return {"sales": sales(period, now), "attention": attention(now),
            "recent_orders": [order_row(o, now) for o in recent]}
