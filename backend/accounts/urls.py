from django.urls import include, path

from .apis import (
    CsrfTokenAPIView,
    CurrentCustomerAPIView,
    ProfileAPIView,
    RegistrationAPIView,
    SignInAPIView,
    SignOutAPIView,
)

auth_urls = [
    path("csrf/", CsrfTokenAPIView.as_view(), name="account-csrf"),
    path("me/", CurrentCustomerAPIView.as_view(), name="account-me"),
    path("register/", RegistrationAPIView.as_view(), name="account-register"),
    path("login/", SignInAPIView.as_view(), name="account-login"),
    path("logout/", SignOutAPIView.as_view(), name="account-logout"),
]
profile_urls = [
    path("profile/", ProfileAPIView.as_view(), name="account-profile"),
    path("addresses/", include("accounts.addresses.urls")),
]
