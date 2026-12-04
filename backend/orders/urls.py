from django.urls import path

from .apis import DemoCheckoutAPIView, OrderDetailAPIView

urlpatterns = [
    path("", DemoCheckoutAPIView.as_view(), name="demo-order-create"),
    path("<uuid:order_id>/", OrderDetailAPIView.as_view(), name="demo-order-detail"),
]
