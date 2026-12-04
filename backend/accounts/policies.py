from core.http import fail


def customer(user):
    return user.is_authenticated and user.is_active and not user.is_staff and not user.is_superuser


def access_error(request):
    if not request.user.is_authenticated:
        return fail("Sign in to manage your saved addresses.", 401)
    if not customer(request.user):
        return fail("Saved addresses are for Studio Shop customers.", 403)
    return None
