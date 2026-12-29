from django.db.models import Count, Prefetch, Q
from prediction import service
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Conversation, Message, Proposition
from .moteur import AssistantIndisponible, repondre
from .serializers import (
    ConversationDetailSerializer, ConversationSerializer, DecisionSerializer, MessageSerializer,
    PropositionSerializer, QuestionSerializer,
)
from .services import PropositionInvalide, accepter, refuser


def mes_conversations(utilisateur):
    return Conversation.objects.filter(utilisateur=utilisateur).filter(
        Q(exploitation=None) | Q(exploitation__culture__code__in=service.codes_actifs())
    )


def propositions_visibles():
    return Proposition.objects.filter(
        Q(exploitation=None) | Q(exploitation__culture__code__in=service.codes_actifs())
    ).select_related("exploitation__culture", "exploitation__gouvernorat")


def messages_affiches():
    """Messages avec leurs propositions (et l'exploitation de chacune) en peu de requêtes."""
    propositions = propositions_visibles()
    return Prefetch("messages", queryset=Message.objects.prefetch_related(Prefetch("propositions", queryset=propositions)))


class ConversationListCreateView(generics.ListCreateAPIView):
    """GET : historique de mes conversations ; POST : nouvelle conversation (exploitation de départ facultative)."""

    serializer_class = ConversationSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return mes_conversations(self.request.user).annotate(nombre_messages=Count("messages"))

    def perform_create(self, serializer):
        serializer.save(utilisateur=self.request.user)


class ConversationDetailView(generics.RetrieveDestroyAPIView):
    """GET : une conversation avec ses messages et propositions ; DELETE : la supprimer (celle d'un autre : 404)."""

    serializer_class = ConversationDetailSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return mes_conversations(self.request.user).annotate(nombre_messages=Count("messages")).prefetch_related(
            messages_affiches()
        )


class MessageCreateView(APIView):
    """POST : poser une question ; renvoie la question et la réponse (avec les propositions éventuelles)."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        conversation = get_object_or_404(mes_conversations(request.user), pk=pk)
        question = QuestionSerializer(data=request.data)
        question.is_valid(raise_exception=True)
        try:
            message_utilisateur, message_assistant = repondre(conversation, question.validated_data["texte"])
        except AssistantIndisponible as erreur:
            return Response({"detail": str(erreur)}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        messages = Message.objects.filter(pk__in=[message_utilisateur.pk, message_assistant.pk]).prefetch_related(
            Prefetch("propositions", queryset=propositions_visibles())
        )
        return Response(
            {"titre": conversation.titre, "messages": MessageSerializer(messages, many=True).data},
            status=status.HTTP_201_CREATED,
        )


class PropositionDecisionView(APIView):
    """POST …/accepter/ (toutes les lignes ou `retenues`) ou …/refuser/ : seule voie qui modifie le planning."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk, decision):
        if decision not in ("accepter", "refuser"):
            return Response({"detail": "Décision inconnue."}, status=status.HTTP_404_NOT_FOUND)
        proposition = get_object_or_404(
            propositions_visibles().select_related("conversation"),
            pk=pk, conversation__utilisateur=request.user,
        )
        try:
            if decision == "accepter":
                choix = DecisionSerializer(data=request.data)
                choix.is_valid(raise_exception=True)
                retenues = choix.validated_data.get("retenues")
                accepter(proposition, set(retenues) if retenues is not None else None)
            else:
                refuser(proposition)
        except PropositionInvalide as erreur:
            return Response({"detail": str(erreur)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(PropositionSerializer(proposition).data)
