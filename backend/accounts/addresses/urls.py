from django.urls import path

from .apis import AddressDetailAPIView, AddressListAPIView, DefaultAddressAPIView

urlpatterns = [
    path("", AddressListAPIView.as_view(), name="address-list"),
    path("<uuid:address_id>/", AddressDetailAPIView.as_view(), name="address-detail"),
    path("<uuid:address_id>/default/", DefaultAddressAPIView.as_view(), name="address-default"),
]
