from django.urls import path

from .apis import AskAPIView, DashboardAPIView, DetailAPIView, SessionAPIView, StockAPIView

urlpatterns = [
    path("session/", SessionAPIView.as_view(), name="operations-session"),
    path("dashboard/", DashboardAPIView.as_view(), name="operations-dashboard"),
    path("ask/", AskAPIView.as_view(), name="operations-ask"),
    path("products/", StockAPIView.as_view(), name="operations-products"),
    path("<str:kind>/<uuid:record_id>/", DetailAPIView.as_view(), name="operations-detail"),
]
