import re

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import JsonResponse
from core.http import ProtectedAPIView, fail, json_fields

from ..models import Address
from ..policies import access_error

MAX_ADDRESSES = 20
LIMITS = {
    "label": 50,
    "recipient": 120,
    "line1": 160,
    "line2": 160,
    "city": 100,
    "region": 100,
    "postal_code": 24,
    "country_code": 2,
}
REQUIRED = {"recipient", "line1", "city", "country_code"}


def validate_address(data, *, partial=False):
    cleaned = {}
    for field, limit in LIMITS.items():
        if field not in data and partial:
            continue
        value = data.get(field, "").strip()
        label = field.replace("_", " ").capitalize()
        if len(value) > limit or any(ord(char) < 32 or ord(char) == 127 for char in value):
            raise ValidationError(f"{label} has invalid characters or is too long.")
        if field in REQUIRED and not value:
            raise ValidationError(f"{label} is required.")
        if field == "country_code":
            if not re.fullmatch(r"[A-Za-z]{2}", value):
                raise ValidationError("Use a two-letter country code, such as NG or CA.")
            value = value.upper()
        cleaned[field] = value
    return cleaned


def owned(request):
    return Address.objects.filter(user_id=request.user.pk)


def lock_customer(request):
    # A stable row serializes writes even before the customer has an address.
    get_user_model().objects.select_for_update().only("pk").get(pk=request.user.pk)


def record(address):
    return {"id": str(address.pk), **{field: getattr(address, field) for field in LIMITS}, "is_default": address.is_default}


class AddressListAPIView(ProtectedAPIView):
    http_method_names = ["get", "post"]

    def get(self, request):
        denied = access_error(request)
        if denied is not None:
            return denied
        return JsonResponse({"addresses": [record(address) for address in owned(request)]})

    def post(self, request):
        denied = access_error(request)
        if denied is not None:
            return denied
        addresses = owned(request)
        try:
            values = validate_address(json_fields(request, set(LIMITS)))
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        with transaction.atomic():
            lock_customer(request)
            if addresses.count() >= MAX_ADDRESSES:
                return fail("You can save up to 20 addresses.", 409)
            address = Address.objects.create(user_id=request.user.pk, is_default=not addresses.filter(is_default=True).exists(), **values)
        return JsonResponse({"address": record(address)}, status=201)


class AddressDetailAPIView(ProtectedAPIView):
    http_method_names = ["get", "patch", "delete"]

    def get(self, request, address_id):
        denied = access_error(request)
        if denied is not None:
            return denied
        addresses = owned(request)
        item = addresses.filter(pk=address_id).first()
        if item is None:
            return fail("Address not found.", 404)
        return JsonResponse({"address": record(item)})

    def patch(self, request, address_id):
        denied = access_error(request)
        if denied is not None:
            return denied
        addresses = owned(request)
        with transaction.atomic():
            lock_customer(request)
            item = addresses.filter(pk=address_id).first()
            if item is None:
                return fail("Address not found.", 404)
            try:
                values = validate_address(json_fields(request, set(LIMITS)), partial=True)
            except ValidationError as exc:
                return fail(" ".join(exc.messages))
            for field, value in values.items():
                setattr(item, field, value)
            if values:
                item.save(update_fields=[*values, "updated_at"])
            return JsonResponse({"address": record(item)})

    def delete(self, request, address_id):
        denied = access_error(request)
        if denied is not None:
            return denied
        addresses = owned(request)
        with transaction.atomic():
            lock_customer(request)
            item = addresses.filter(pk=address_id).first()
            if item is None:
                return fail("Address not found.", 404)
            was_default = item.is_default
            item.delete()
            if was_default:
                replacement = addresses.order_by("created_at", "pk").first()
                if replacement is not None:
                    addresses.filter(pk=replacement.pk).update(is_default=True)
            return JsonResponse({"deleted": True})


class DefaultAddressAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request, address_id):
        denied = access_error(request)
        if denied is not None:
            return denied
        with transaction.atomic():
            lock_customer(request)
            addresses = owned(request)
            item = addresses.filter(pk=address_id).first()
            if item is None:
                return fail("Address not found.", 404)
            if not item.is_default:
                addresses.filter(is_default=True).update(is_default=False)
                item.is_default = True
                item.save(update_fields=["is_default", "updated_at"])
            return JsonResponse({"address": record(item)})
