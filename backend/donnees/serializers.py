from rest_framework import serializers

from referentiels.models import Culture, SaisonAgricole

from .models import RendementHistorique


class RendementHistoriqueSerializer(serializers.ModelSerializer):
    pcode = serializers.CharField(source="gouvernorat.pcode", read_only=True)
    campagne = serializers.CharField(source="campagne.libelle", read_only=True)

    class Meta:
        model = RendementHistorique
        fields = ["pcode", "annee", "campagne", "rendement_t_ha", "superficie_ha", "production_t"]


class ParametresHistoriqueSerializer(serializers.Serializer):
    """Paramètres de GET /api/donnees/historique/ : ?culture= (obligatoire), ?campagne= (défaut : la dernière)."""

    culture = serializers.SlugRelatedField(
        slug_field="code", queryset=Culture.objects.all(),
        error_messages={"does_not_exist": "Culture inconnue.", "required": "Précisez la culture (?culture=…)."},
    )
    campagne = serializers.SlugRelatedField(
        slug_field="libelle", queryset=SaisonAgricole.objects.all(), required=False,
        error_messages={"does_not_exist": "Campagne inconnue (format : 2019-2020)."},
    )
