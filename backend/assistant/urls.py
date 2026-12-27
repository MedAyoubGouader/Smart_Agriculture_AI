from django.urls import path

from .views import ConversationDetailView, ConversationListCreateView, MessageCreateView, PropositionDecisionView

app_name = "assistant"

# domain.com/api/assistant/...
urlpatterns = [
    path("conversations/", ConversationListCreateView.as_view(), name="conversations"),
    path("conversations/<int:pk>/", ConversationDetailView.as_view(), name="conversation"),
    path("conversations/<int:pk>/messages/", MessageCreateView.as_view(), name="messages"),
    path("propositions/<int:pk>/<str:decision>/", PropositionDecisionView.as_view(), name="decision"),
]
