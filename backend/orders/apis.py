import json

from django.http import JsonResponse

from accounts.policies import access_error
from core.http import ProtectedAPIView, UncachedAPIView, fail

from .models import Order
from .services import CheckoutError, parse_checkout, place_demo_order


def order_data(order):
    return {
        "id": str(order.pk), "status": order.status, "is_demo": True,
        "created_at": order.created_at.isoformat(), "address": order.address_snapshot,
        "currency": order.currency, "subtotal_minor": order.subtotal_minor,
        "shipping_minor": order.shipping_minor, "total_minor": order.total_minor,
        "items": [{
            "name": item.name, "image_url": item.image_url, "quantity": item.quantity,
            "unit_price_minor": item.unit_price_minor,
        } for item in order.items.all()],
    }


class DemoCheckoutAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request):
        denied = access_error(request)
        if denied is not None:
            return denied
        if request.content_type != "application/json" or len(request.body) > 8192:
            return fail("Send checkout details as JSON.")
        try:
            payload = json.loads(request.body)
        except (ValueError, UnicodeError):
            return fail("The checkout details are invalid.")
        try:
            args = parse_checkout(payload, request.headers.get("Idempotency-Key"))
            order, created = place_demo_order(request.user, *args)
        except CheckoutError as exc:
            return fail(str(exc), exc.status)
        return JsonResponse({"order": order_data(order)}, status=201 if created else 200)


class OrderDetailAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request, order_id):
        denied = access_error(request)
        if denied is not None:
            return denied
        order = Order.objects.prefetch_related("items").filter(customer=request.user, pk=order_id).first()
        if order is None:
            return fail("Order not found.", 404)
        return JsonResponse({"order": order_data(order)})
