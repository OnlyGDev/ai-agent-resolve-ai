from django.urls import path

from .apis import ChatTicketAPIView, OpenTicketsAPIView

urlpatterns = [
    path("", OpenTicketsAPIView.as_view(), name="support-open-tickets"),
    path("from-chat/<uuid:conversation_id>/", ChatTicketAPIView.as_view(), name="support-chat-ticket"),
]
