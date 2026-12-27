from decimal import Decimal

from rest_framework import serializers

from referentiels.models import Culture, Gouvernorat

from . import calculs
from .models import ImportPredictions, MetriqueModele


class MetriqueModeleSerializer(serializers.ModelSerializer):
    culture = serializers.CharField(source="culture.code", read_only=True)
    culture_nom = serializers.CharField(source="culture.nom", read_only=True)
    niveau = serializers.CharField(source="culture.niveau", read_only=True)
    niveau_libelle = serializers.CharField(source="culture.get_niveau_display", read_only=True)
    sigma = serializers.FloatField(source="ecart_type_erreur", read_only=True)
    bat_reference = serializers.BooleanField(read_only=True, allow_null=True)
    nombre_predictions = serializers.IntegerField(read_only=True)

    class Meta:
        model = MetriqueModele
        fields = [
            "culture", "culture_nom", "niveau", "niveau_libelle", "version_modele", "mae", "mae_reference",
            "bat_reference", "rmse", "r2", "sigma", "annees_test", "nombre_predictions",
        ]


class ImportPredictionsSerializer(serializers.ModelSerializer):
    class Meta:
        model = ImportPredictions
        fields = ["date", "fichiers", "nombre_predictions", "nombre_metriques", "avertissements"]


class CultureCatalogueSerializer(serializers.ModelSerializer):
    """Une culture du catalogue de la carte : niveau, années d'historique, campagne prévue (sans valeurs)."""

    categorie = serializers.CharField(source="categorie.code", read_only=True)
    categorie_nom = serializers.CharField(source="categorie.nom", read_only=True)
    niveau_libelle = serializers.CharField(source="get_niveau_display", read_only=True)
    historique = serializers.SerializerMethodField()
    prevision = serializers.SerializerMethodField()

    class Meta:
        model = Culture
        fields = ["code", "nom", "categorie", "categorie_nom", "niveau", "niveau_libelle", "historique", "prevision"]

    def get_historique(self, culture):
        if not culture.annee_min:
            return None
        return {
            "premiere_campagne": f"{culture.annee_min - 1}-{culture.annee_min}",
            "derniere_campagne": f"{culture.annee_max - 1}-{culture.annee_max}",
            "nombre_gouvernorats": culture.gouvernorats_historique,
        }

    def get_prevision(self, culture):
        if not culture.nombre_predictions:
            return None
        metrique = getattr(culture, "metrique", None)
        return {
            "campagne": self.context["campagne"],
            "nombre_gouvernorats": culture.gouvernorats_predits,
            "nationale": culture.nombre_nationales > 0,
            "version_modele": culture.version_modele,
            "bat_reference": metrique.bat_reference if metrique else None,
        }


class ParametresCarteSerializer(serializers.Serializer):
    """Paramètres de GET /api/prediction/carte/ (validation comme un formulaire)."""

    culture = serializers.SlugRelatedField(
        slug_field="code", queryset=Culture.objects.all(),
        error_messages={"does_not_exist": "Culture inconnue.", "required": "Précisez la culture (?culture=…)."},
    )
    confiance = serializers.FloatField(required=False, default=calculs.CONFIANCE, min_value=0.5, max_value=0.99)


class ParametresFormulaireSerializer(serializers.Serializer):
    """Paramètres de GET /api/prediction/estimation/formulaire/ : la culture et le gouvernorat choisis."""

    culture = serializers.SlugRelatedField(
        slug_field="code", queryset=Culture.objects.all(),
        error_messages={"does_not_exist": "Culture inconnue.", "required": "Choisissez une culture."},
    )
    gouvernorat = serializers.SlugRelatedField(
        slug_field="pcode", queryset=Gouvernorat.objects.all(),
        error_messages={"does_not_exist": "Gouvernorat inconnu.", "required": "Choisissez un gouvernorat."},
    )


class EstimationSerializer(ParametresFormulaireSerializer):
    """Corps de POST /api/prediction/estimation/ : le cas de l'agriculteur et ses réponses au formulaire."""

    superficie_ha = serializers.DecimalField(
        max_digits=9, decimal_places=2, required=False, allow_null=True,
        min_value=Decimal("0.01"), max_value=Decimal("100000"),
        error_messages={"min_value": "Superficie en hectares, supérieure à 0."},
    )
    reponses = serializers.DictField(child=serializers.CharField(allow_blank=True), required=False, default=dict)
    confiance = serializers.FloatField(required=False, default=calculs.CONFIANCE, min_value=0.5, max_value=0.99)
