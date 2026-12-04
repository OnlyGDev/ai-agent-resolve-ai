from django.urls import path

from .apis import HealthAPIView

urlpatterns = [path("health/", HealthAPIView.as_view(), name="health")]
