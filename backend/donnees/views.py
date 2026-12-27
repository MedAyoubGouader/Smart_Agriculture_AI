from django.db.models import Avg, Q, Sum
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from referentiels.models import Gouvernorat

from .models import RendementHistorique
from .serializers import ParametresHistoriqueSerializer, RendementHistoriqueSerializer

# Historique officiel = information publique (visiteurs compris). Jamais de prévision ici.


def moyennes_par_gouvernorat(culture, pcode=None):
    """
    Rendement moyen officiel de chaque gouvernorat, toutes années : production totale / superficie totale
    (moyenne simple des rendements si des surfaces manquent).
    """
    lignes = RendementHistorique.objects.filter(culture=culture)
    if pcode:
        lignes = lignes.filter(gouvernorat__pcode=pcode)
    complet = Q(superficie_ha__isnull=False, production_t__isnull=False)
    totaux = lignes.values("gouvernorat__pcode").annotate(
        production=Sum("production_t", filter=complet), superficie=Sum("superficie_ha", filter=complet),
        moyenne_simple=Avg("rendement_t_ha"),
    )
    return {
        t["gouvernorat__pcode"]: (t["production"] / t["superficie"]) if t["superficie"] else t["moyenne_simple"]
        for t in totaux
    }


def ecart(valeur, moyenne):
    return round((valeur - moyenne) / moyenne * 100, 1) if moyenne else None


class HistoriqueCarteView(APIView):
    """GET : rendements observés d'une culture pour une campagne, par gouvernorat (carte en mode historique)."""

    permission_classes = [AllowAny]

    def get(self, request):
        parametres = ParametresHistoriqueSerializer(data=request.query_params)
        parametres.is_valid(raise_exception=True)
        culture = parametres.validated_data["culture"]
        lignes = RendementHistorique.objects.filter(culture=culture).select_related("gouvernorat", "campagne")
        campagnes = list(lignes.order_by("-annee").values_list("campagne__libelle", flat=True).distinct())
        campagne = parametres.validated_data.get("campagne")
        libelle = campagne.libelle if campagne else (campagnes[0] if campagnes else None)
        moyennes = moyennes_par_gouvernorat(culture)
        valeurs = []
        for ligne in lignes.filter(campagne__libelle=libelle).order_by("gouvernorat__pcode"):
            donnees = RendementHistoriqueSerializer(ligne).data
            moyenne = moyennes.get(ligne.gouvernorat.pcode)
            donnees["moyenne_t_ha"] = round(moyenne, 3) if moyenne else None
            donnees["ecart_moyenne_pct"] = ecart(ligne.rendement_t_ha, moyenne)
            valeurs.append(donnees)
        return Response({
            "culture": culture.code,
            "campagne": libelle,
            "campagnes": sorted(campagnes),
            "gouvernorats": valeurs,
        })


class HistoriqueSeriesView(APIView):
    """
    GET : toutes les années observées d'une culture, pour tous les gouvernorats (frise et lecture animée de la
    carte), + la moyenne officielle de chaque gouvernorat. ?culture= obligatoire. Format compact.
    """

    permission_classes = [AllowAny]

    def get(self, request):
        parametres = ParametresHistoriqueSerializer(data=request.query_params)
        parametres.is_valid(raise_exception=True)
        culture = parametres.validated_data["culture"]
        lignes = RendementHistorique.objects.filter(culture=culture).order_by("annee", "gouvernorat__pcode").values_list(
            "gouvernorat__pcode", "annee", "rendement_t_ha", "superficie_ha", "production_t"
        )
        return Response({
            "culture": culture.code,
            "moyennes": {p: round(m, 3) for p, m in moyennes_par_gouvernorat(culture).items()},
            "colonnes": ["pcode", "annee", "rendement_t_ha", "superficie_ha", "production_t"],
            "valeurs": [list(l) for l in lignes],
        })


class HistoriqueGouvernoratView(APIView):
    """GET : série complète d'une culture dans un gouvernorat (graphique de la fiche région). ?culture= obligatoire."""

    permission_classes = [AllowAny]

    def get(self, request, pcode):
        gouvernorat = get_object_or_404(Gouvernorat, pcode=pcode)
        parametres = ParametresHistoriqueSerializer(data=request.query_params)
        parametres.is_valid(raise_exception=True)
        culture = parametres.validated_data["culture"]
        serie = RendementHistorique.objects.filter(culture=culture, gouvernorat=gouvernorat).select_related(
            "gouvernorat", "campagne"
        ).order_by("annee")
        moyenne = moyennes_par_gouvernorat(culture, pcode).get(pcode)
        return Response({
            "pcode": gouvernorat.pcode,
            "nom": gouvernorat.nom,
            "culture": culture.code,
            "moyenne_t_ha": round(moyenne, 3) if moyenne else None,
            "serie": RendementHistoriqueSerializer(serie, many=True).data,
        })
