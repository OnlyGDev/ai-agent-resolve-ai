from django.urls import path

from .consumers import ConversationUpdatesConsumer

websocket_urlpatterns = [
    path("ws/support/<uuid:conversation_id>/", ConversationUpdatesConsumer.as_asgi()),
]
