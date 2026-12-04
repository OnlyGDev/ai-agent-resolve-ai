from django.urls import path

from ..apis import OrderDetailAPIView
from .apis import DelayedOrderExampleAPIView, OrderHistoryAPIView, OrderTrackingAPIView

urlpatterns = [
    path("", OrderHistoryAPIView.as_view(), name="customer-orders"),
    path("demo-delayed/", DelayedOrderExampleAPIView.as_view(), name="demo-delayed-order"),
    path("<uuid:order_id>/", OrderDetailAPIView.as_view(), name="customer-order-detail"),
    path("<uuid:order_id>/tracking/", OrderTrackingAPIView.as_view(), name="customer-order-tracking"),
]
