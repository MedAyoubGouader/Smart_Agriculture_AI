from rest_framework import serializers

from planning.serializers import MesExploitationsField

from .models import Conversation, Message, Proposition

LONGUEUR_MAX_QUESTION = 2000


class PropositionSerializer(serializers.ModelSerializer):
    exploitation_nom = serializers.CharField(source="exploitation.nom", read_only=True, default=None)
    culture_nom = serializers.CharField(source="exploitation.culture.nom", read_only=True, default=None)
    gouvernorat_nom = serializers.CharField(source="exploitation.gouvernorat.nom", read_only=True, default=None)

    class Meta:
        model = Proposition
        fields = [
            "id", "type", "statut", "resume", "exploitation", "exploitation_nom", "culture_nom", "gouvernorat_nom",
            "contenu", "date_creation", "date_decision",
        ]


class MessageSerializer(serializers.ModelSerializer):
    """Message affiché : le texte seulement (les échanges techniques avec le modèle restent sur le serveur)."""

    propositions = PropositionSerializer(many=True, read_only=True)

    class Meta:
        model = Message
        fields = ["id", "role", "texte", "propositions", "date_creation"]


class ConversationSerializer(serializers.ModelSerializer):
    """Liste (historique des conversations) et création, avec une exploitation de départ facultative."""

    exploitation = MesExploitationsField(required=False, allow_null=True)
    nombre_messages = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Conversation
        fields = ["id", "titre", "exploitation", "nombre_messages", "date_creation", "date_modification"]
        read_only_fields = ["id", "titre", "date_creation", "date_modification"]


class ConversationDetailSerializer(ConversationSerializer):
    messages = MessageSerializer(many=True, read_only=True)

    class Meta(ConversationSerializer.Meta):
        fields = [*ConversationSerializer.Meta.fields, "messages"]


class QuestionSerializer(serializers.Serializer):
    texte = serializers.CharField(
        max_length=LONGUEUR_MAX_QUESTION, trim_whitespace=True,
        error_messages={"blank": "Écrivez votre question.", "max_length": "Question trop longue (2000 caractères au plus)."},
    )


class DecisionSerializer(serializers.Serializer):
    """Accepter tout (retenues absent) ou seulement certaines lignes (indices dans la proposition)."""

    retenues = serializers.ListField(child=serializers.IntegerField(min_value=0), required=False, allow_null=True)
