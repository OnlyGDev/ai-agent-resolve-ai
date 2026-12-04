from hashlib import sha256

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email, RegexValidator
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.middleware.csrf import get_token

from core.http import ProtectedAPIView, UncachedAPIView, fail, json_fields

from .models import CustomerProfile
from .policies import customer

User = get_user_model()
name_limits = {"first_name": 150, "last_name": 150, "phone": 32}
phone_validator = RegexValidator(r"\A[+0-9(). -]+\Z", "Use digits and standard phone punctuation.")


def throttle(request, action, limit):
    # The local demo uses Django's default per-process cache. Use a shared
    # cache and edge rate limits before serving public traffic.
    address = request.META.get("REMOTE_ADDR", "")
    key = "studio-auth:" + action + ":" + sha256(address.encode()).hexdigest()
    if cache.add(key, 1, 60):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:
        cache.add(key, 1, 60)
        return False


def basic_user(user):
    return {"email": user.email, "first_name": user.first_name, "last_name": user.last_name}


def profile_fields(data):
    cleaned = {}
    for key, limit in name_limits.items():
        if key not in data:
            continue
        value = data[key].strip()
        if len(value) > limit:
            raise ValidationError(f"{key.replace('_', ' ').capitalize()} is too long.")
        if key == "first_name" and not value:
            raise ValidationError("Enter a first name.")
        if key == "phone" and value:
            phone_validator(value)
        cleaned[key] = value
    return cleaned


class CsrfTokenAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request):
        return JsonResponse({"csrf_token": get_token(request)})


class CurrentCustomerAPIView(UncachedAPIView):
    http_method_names = ["get"]

    def get(self, request):
        return JsonResponse({"user": basic_user(request.user) if customer(request.user) else None})


class RegistrationAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request):
        if request.user.is_authenticated:
            return fail("Sign out before creating another account.", 409)
        if throttle(request, "register", 8):
            return fail("Too many attempts. Try again in a minute.", 429)
        try:
            data = json_fields(request, {"email", "first_name", "last_name", "password"})
            email = User.objects.normalize_email(data.get("email", ""))
            if len(email) > 254:
                raise ValidationError("Enter a valid email address.")
            validate_email(email)
            names = profile_fields({"first_name": data.get("first_name", ""), "last_name": data.get("last_name", "")})
            password = data.get("password", "")
            if not password or len(password) > 256:
                raise ValidationError("Enter a password between 8 and 256 characters.")
            validate_password(password, User(email=email, **names))
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        try:
            with transaction.atomic():
                user = User.objects.create_user(email=email, password=password, **names)
                CustomerProfile.objects.create(user=user)
        except IntegrityError:
            return fail("Couldn’t create an account. If you already have one, sign in.")
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        return JsonResponse({"user": basic_user(user)}, status=201)


class SignInAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request):
        if throttle(request, "login", 20):
            return fail("Too many attempts. Try again in a minute.", 429)
        invalid = "Email or password is incorrect."
        try:
            data = json_fields(request, {"email", "password"})
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        email = User.objects.normalize_email(data.get("email", ""))
        password = data.get("password", "")
        if not email or len(email) > 254 or not password or len(password) > 256:
            return fail(invalid, 401)
        user = authenticate(request, email=email, password=password)
        if user is None or user.is_staff or user.is_superuser:
            return fail(invalid, 401)
        login(request, user)
        return JsonResponse({"user": basic_user(user)})


class SignOutAPIView(ProtectedAPIView):
    http_method_names = ["post"]

    def post(self, request):
        logout(request)
        return JsonResponse({"user": None})



class ProfileAPIView(ProtectedAPIView):
    http_method_names = ["get", "patch"]

    @staticmethod
    def _access_error(request):
        if not request.user.is_authenticated:
            return fail("Sign in to view your profile.", 401)
        if not customer(request.user):
            return fail("This page is for Studio Shop customers.", 403)

    @staticmethod
    def _profile_response(user):
        record = CustomerProfile.objects.filter(user=user).values("phone").first()
        return JsonResponse({"user": {**basic_user(user), "phone": record["phone"] if record else ""}})

    def get(self, request):
        denied = self._access_error(request)
        if denied is not None:
            return denied
        return self._profile_response(request.user)

    def patch(self, request):
        denied = self._access_error(request)
        if denied is not None:
            return denied
        user = request.user
        try:
            data = profile_fields(json_fields(request, set(name_limits)))
        except ValidationError as exc:
            return fail(" ".join(exc.messages))
        with transaction.atomic():
            user = User.objects.select_for_update().get(pk=user.pk)
            names = {key: val for key, val in data.items() if key != "phone"}
            for key, val in names.items():
                setattr(user, key, val)
            if names:
                user.save(update_fields=list(names))
            if "phone" in data:
                CustomerProfile.objects.update_or_create(user=user, defaults={"phone": data["phone"]})
        return self._profile_response(user)
