from django.contrib import admin
from django.urls import include, path

from accounts.urls import auth_urls, profile_urls

from support_tickets.webhooks import clickup_resolution_webhook

urlpatterns = [
    path("api/webhooks/clickup/", clickup_resolution_webhook, name="clickup-resolution-webhook"),
    path("admin/", admin.site.urls),
    path("api/auth/", include(auth_urls)),
    path("api/account/", include(profile_urls)),
    path("api/", include("core.urls")),
    path("api/", include("catalog.urls")),
    path("api/demo-orders/", include("orders.urls")),
    path("api/orders/", include("orders.history.urls")),
    path("api/support/", include("support_chat.urls")),
    path("api/staff/", include("operations.urls")),
]
