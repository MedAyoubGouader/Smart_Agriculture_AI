from rest_framework import generics
from rest_framework.permissions import AllowAny

from .models import Categorie, Culture, Gouvernorat, SaisonAgricole
from .serializers import (
    CategorieSerializer,
    CultureSerializer,
    GouvernoratSerializer,
    SaisonAgricoleSerializer,
)

# Référentiels = informations publiques, en lecture seule (visiteurs compris).


class GouvernoratListView(generics.ListAPIView):
    """GET : les 24 gouvernorats."""

    queryset = Gouvernorat.objects.all()
    serializer_class = GouvernoratSerializer
    permission_classes = [AllowAny]


class GouvernoratDetailView(generics.RetrieveAPIView):
    """GET : un gouvernorat, par son pcode (ex. /gouvernorats/TN21/)."""

    queryset = Gouvernorat.objects.all()
    serializer_class = GouvernoratSerializer
    permission_classes = [AllowAny]
    lookup_field = "pcode"


class CategorieListView(generics.ListAPIView):
    queryset = Categorie.objects.all()
    serializer_class = CategorieSerializer
    permission_classes = [AllowAny]


class CultureListView(generics.ListAPIView):
    """GET : les cultures avec leur catégorie et leur niveau de prédiction."""

    def get_queryset(self):
        from prediction.service import codes_actifs
        return Culture.objects.filter(code__in=codes_actifs()).select_related("categorie")

    serializer_class = CultureSerializer
    permission_classes = [AllowAny]


class SaisonAgricoleListView(generics.ListAPIView):
    """GET : les campagnes agricoles (de la plus récente à la plus ancienne)."""

    queryset = SaisonAgricole.objects.all()
    serializer_class = SaisonAgricoleSerializer
    permission_classes = [AllowAny]
