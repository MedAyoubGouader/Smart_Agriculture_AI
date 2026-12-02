from rest_framework import serializers

from .models import Categorie, Culture, Gouvernorat, SaisonAgricole


class GouvernoratSerializer(serializers.ModelSerializer):
    class Meta:
        model = Gouvernorat
        fields = ["pcode", "nom", "nom_ar", "region"]


class CategorieSerializer(serializers.ModelSerializer):
    class Meta:
        model = Categorie
        fields = ["code", "nom"]


class CultureSerializer(serializers.ModelSerializer):
    categorie = serializers.SlugRelatedField(slug_field="code", read_only=True)
    categorie_nom = serializers.CharField(source="categorie.nom", read_only=True)
    niveau_libelle = serializers.CharField(source="get_niveau_display", read_only=True)

    class Meta:
        model = Culture
        fields = ["code", "nom", "categorie", "categorie_nom", "niveau", "niveau_libelle"]


class SaisonAgricoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = SaisonAgricole
        fields = ["libelle", "date_debut", "date_fin"]
