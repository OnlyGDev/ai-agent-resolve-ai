from django.urls import include, path

from .apis import (ConversationDetailAPIView, ConversationFeedbackAPIView, ConversationListAPIView, MessageCreateAPIView,
                   MessageRetryAPIView)

from .customer_help import HelpArticleView

urlpatterns = [
    path("help/", HelpArticleView.as_view(), name="support-help-center"),
    path("help/<slug:slug>/", HelpArticleView.as_view(), name="support-help-article"),
    path("conversations/", ConversationListAPIView.as_view(), name="support-conversations"),
    path("conversations/<uuid:conversation_id>/", ConversationDetailAPIView.as_view(), name="support-conversation"),
    path("conversations/<uuid:conversation_id>/messages/", MessageCreateAPIView.as_view(), name="support-message"),
    path("conversations/<uuid:conversation_id>/messages/<uuid:message_id>/retry/",
         MessageRetryAPIView.as_view(), name="support-retry"),
    path("conversations/<uuid:conversation_id>/feedback/", ConversationFeedbackAPIView.as_view(), name="support-feedback"),
    path("tickets/", include("support_tickets.urls")),
]
