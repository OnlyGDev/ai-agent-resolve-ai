import json

from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect


@method_decorator(never_cache, name="dispatch")
class UncachedAPIView(View):
    """Keep Django's request/response behavior for session-backed JSON endpoints."""


@method_decorator(csrf_protect, name="dispatch")
class ProtectedAPIView(UncachedAPIView):
    """Check CSRF explicitly on writes, including anonymous sign-in and registration."""


def fail(message, status=400):
    return JsonResponse({"error": message}, status=status)


def json_fields(request, allowed):
    if request.content_type != "application/json":
        raise ValidationError("Send JSON to this endpoint.")
    if len(request.body) > 8192:
        raise ValidationError("The request is too large.")
    try:
        data = json.loads(request.body)
    except (ValueError, UnicodeError):
        raise ValidationError("The request is not valid JSON.") from None
    if not isinstance(data, dict) or data.keys() - allowed or not all(isinstance(value, str) for value in data.values()):
        raise ValidationError("The request contains unexpected fields.")
    return data
