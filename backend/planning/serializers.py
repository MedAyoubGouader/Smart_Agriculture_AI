from rest_framework import serializers

from exploitations.models import Exploitation
from prediction import service

from .models import Tache


class MesExploitationsField(serializers.PrimaryKeyRelatedField):
    """Exploitation donnée par son id, limitée à celles de l'utilisateur connecté (celle d'un autre : « introuvable »)."""

    default_error_messages = {
        "does_not_exist": "Exploitation introuvable.",
        "required": "Choisissez une exploitation.",
        "null": "Choisissez une exploitation.",
        "incorrect_type": "Exploitation introuvable.",
    }

    def get_queryset(self):
        return Exploitation.objects.filter(proprietaire=self.context["request"].user, culture__code__in=service.codes_actifs())


class TacheSerializer(serializers.ModelSerializer):
    """Équivalent API d'un ModelForm pour une tâche du planning."""

    exploitation = MesExploitationsField()

    class Meta:
        model = Tache
        fields = [
            "id", "exploitation", "titre", "type", "date", "explication", "priorite", "faite", "source",
            "date_creation", "date_modification",
        ]
        read_only_fields = ["id", "date_creation", "date_modification"]
        extra_kwargs = {
            "titre": {"error_messages": {"blank": "Donnez un titre à la tâche."}},
            "date": {"error_messages": {"invalid": "Date invalide (AAAA-MM-JJ).", "null": "Choisissez une date."}},
        }

    def validate_titre(self, valeur):
        valeur = valeur.strip()
        if not valeur:
            raise serializers.ValidationError("Donnez un titre à la tâche.")
        return valeur


class TacheProposeeSerializer(serializers.ModelSerializer):
    """Une tâche d'un plan (sans exploitation : elle est donnée une fois pour tout le plan)."""

    class Meta:
        model = Tache
        fields = ["titre", "type", "date", "explication", "priorite"]

    def validate_titre(self, valeur):
        valeur = valeur.strip()
        if not valeur:
            raise serializers.ValidationError("Donnez un titre à la tâche.")
        return valeur


class AjoutPlanSerializer(serializers.Serializer):
    """POST d'un plan : plusieurs tâches pour une exploitation, avec ou sans remplacement de l'ancien plan."""

    exploitation = MesExploitationsField()
    taches = TacheProposeeSerializer(many=True, allow_empty=False)
    remplacer = serializers.BooleanField(default=False)
