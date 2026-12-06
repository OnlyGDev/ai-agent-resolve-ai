from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils import timezone

from accounts.apis import throttle
from core.http import ProtectedAPIView, UncachedAPIView, fail, json_fields
from support_chat.provider import ReplyUnavailable
from support_tickets.models import SupportTicket

from .assistant import select_query
from .metrics import PERIODS, attention, dashboard, order_row, orders_with_status, sales, stock_report, ticket_list, ticket_row


def allowed(user):
    return user.is_authenticated and user.is_active and user.is_staff and user.is_superuser


def deny(request):
    if not settings.STAFF_OPERATIONS_ENABLED:
        return fail("Staff operations are not enabled.", 404)
    if not request.user.is_authenticated:
        return fail("Sign in as a Studio Shop administrator.", 401)
    if not allowed(request.user):
        return fail("This dashboard is restricted to Studio Shop administrators.", 403)
    return None


class SessionAPIView(ProtectedAPIView):
    http_method_names = ["get", "post", "delete"]

    def get(self, request):
        denied = deny(request)
        return denied if denied is not None else JsonResponse({"name": request.user.first_name or "Administrator"})

    def post(self, request):
        if not settings.STAFF_OPERATIONS_ENABLED:
            return fail("Staff operations are not enabled.", 404)
        if throttle(request, "staff-login", 12):
            return fail("Too many attempts. Try again in a minute.", 429)
        try:
            body = json_fields(request, {"email", "password"})
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        email, password = body.get("email", "").strip().lower(), body.get("password", "")
        invalid = "Administrator email or password is incorrect."
        if not (0 < len(email) <= 254 and 0 < len(password) <= 256):
            return fail(invalid, 401)
        user = authenticate(request, email=email, password=password)
        if user is None or not allowed(user):
            return fail(invalid, 401)
        login(request, user)
        return JsonResponse({"name": user.first_name or "Administrator"})

    def delete(self, request):
        denied = deny(request)
        if denied is not None:
            return denied
        logout(request)
        return JsonResponse({"name": None})


class DashboardAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request):
        denied = deny(request)
        if denied is not None:
            return denied
        period = request.GET.get("period", "today")
        if period not in PERIODS:
            return fail("Choose one of the supported date ranges.")
        return JsonResponse(dashboard(period))


class StockAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request):
        denied = deny(request)
        return denied if denied is not None else JsonResponse(stock_report())


class DetailAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request, kind, record_id):
        denied = deny(request)
        if denied is not None:
            return denied
        if kind == "orders":
            row = orders_with_status().select_related("shipment").filter(pk=record_id).first()
            result = order_row(row, timezone.now()) if row else None
        elif kind == "tickets":
            row = SupportTicket.objects.filter(pk=record_id).first()
            result = ticket_row(row, include_summary=True) if row else None
        else:
            result = None
        return JsonResponse(result) if result else fail("Record not found.", 404)


class AskAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request):
        denied = deny(request)
        if denied is not None:
            return denied
        if throttle(request, "staff-ask", 12):
            return fail("Too many questions. Try again in a minute.", 429)
        try:
            question = json_fields(request, {"question"}).get("question", "").strip()
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        if not 0 < len(question) <= 400:
            return fail("Enter a question of 1 to 400 characters.")
        try:
            selected = select_query(question)
        except ReplyUnavailable:
            return fail("The assistant is unavailable. You can still use the dashboard.", 503)
        if not selected:
            return JsonResponse({"kind": "unsupported"})
        name, args = selected
        now = timezone.now()
        if name == "read_sales":
            payload = sales(args["period"], now)
        elif name == "read_attention":
            payload = attention(now)
        elif name == "read_inventory":
            payload = stock_report(now)
        else:
            payload = ticket_list()
        return JsonResponse({"kind": name, "data": payload})
