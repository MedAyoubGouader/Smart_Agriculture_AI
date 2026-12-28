from django.db.models import Count, Max, Min, Q
from django.shortcuts import get_object_or_404
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from core.permissions import EstAdministrateur
from donnees.models import RendementHistorique
from referentiels.models import Culture, Gouvernorat

from . import calculs, service
from .models import ImportPredictions, MetriqueModele, Prediction
from .selection import campagne_prevision, presenter, sigmas
from .serializers import (
    CultureCatalogueSerializer,
    EstimationSerializer,
    ImportPredictionsSerializer,
    MetriqueModeleSerializer,
    ParametresCarteSerializer,
    ParametresFormulaireSerializer,
)

SEUILS = {"confiance": calculs.CONFIANCE, "classe_pct": calculs.SEUIL_CLASSE_PCT, "faible": calculs.SEUIL_FAIBLE}


def infos_culture(culture):
    return {
        "code": culture.code, "nom": culture.nom, "categorie": culture.categorie.code,
        "categorie_nom": culture.categorie.nom, "niveau": culture.niveau, "niveau_libelle": culture.get_niveau_display(),
    }


class CatalogueView(generics.ListAPIView):
    """
    GET (public) : cultures qui ont un historique ou une prévision, avec leur niveau.
    Aucune valeur prédite ici : le catalogue de la carte est visible sans compte.
    """

    serializer_class = CultureCatalogueSerializer
    permission_classes = [AllowAny]
    pagination_class = None

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "campagne": self.campagne}

    def get_queryset(self):
        self.campagne = campagne_prevision()
        de_la_campagne = Q(predictions__campagne__libelle=self.campagne)
        fiable = de_la_campagne & Q(predictions__rendement_predit_t_ha__isnull=False) & ~Q(
            predictions__classe=Prediction.Classe.NON_FIABLE
        )
        return (
            Culture.objects.select_related("categorie", "metrique")
            .annotate(
                annee_min=Min("historique__annee"),
                annee_max=Max("historique__annee"),
                gouvernorats_historique=Count("historique__gouvernorat", distinct=True),
                nombre_predictions=Count("predictions", filter=de_la_campagne, distinct=True),
                gouvernorats_predits=Count("predictions__gouvernorat", filter=fiable, distinct=True),
                nombre_nationales=Count(
                    "predictions", filter=de_la_campagne & Q(predictions__gouvernorat__isnull=True), distinct=True
                ),
                version_modele=Max("predictions__version_modele", filter=de_la_campagne),
            )
            .filter(Q(annee_min__isnull=False) | Q(nombre_predictions__gt=0))
            .order_by("ordre", "nom")  # l'ordre du Meta est ignoré avec un GROUP BY
        )


class CartePredictionView(APIView):
    """
    GET (compte obligatoire) : prévisions de la campagne à venir pour une culture, par gouvernorat.
    ?culture=ble_dur (obligatoire) ; ?confiance=0.9 recalcule la fourchette (défaut 0.8).
    Niveau « national » : une seule valeur (champ « nationale »), les gouvernorats restent gris.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        parametres = ParametresCarteSerializer(data=request.query_params)
        parametres.is_valid(raise_exception=True)
        culture, confiance = parametres.validated_data["culture"], parametres.validated_data["confiance"]
        campagne = campagne_prevision()
        metrique = MetriqueModele.objects.filter(culture=culture).first()
        sigma = metrique.ecart_type_erreur if metrique else None
        lignes = (
            Prediction.objects.filter(culture=culture, campagne__libelle=campagne)
            .select_related("gouvernorat")
            .order_by("gouvernorat__pcode")
        )
        valeurs = [presenter(p, sigma, confiance) for p in lignes]
        return Response({
            "culture": infos_culture(culture),
            "campagne": campagne,
            "seuils": {**SEUILS, "confiance": confiance},
            "metrique": MetriqueModeleSerializer(metrique).data if metrique else None,
            "nationale": next((v for v in valeurs if v["nationale"]), None),
            "gouvernorats": [v for v in valeurs if not v["nationale"]],
        })


class EstimationsPasseesView(APIView):
    """
    GET (compte obligatoire) : estimations du modèle pour les campagnes PASSÉES sans chiffre officiel
    (ex. céréales 2020-2021 → 2024-2025 : les statistiques officielles complètes s'arrêtent en 2020).
    Seulement là où l'historique officiel n'a pas de valeur : un chiffre officiel l'emporte toujours.
    Jamais présentées comme observées : le frontend les affiche à part (« estimation du modèle »).
    ?culture= obligatoire ; ?pcode= facultatif. Format compact, comme /api/donnees/series/.
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        parametres = ParametresCarteSerializer(data=request.query_params)
        parametres.is_valid(raise_exception=True)
        culture = parametres.validated_data["culture"]
        lignes = Prediction.objects.filter(
            culture=culture, gouvernorat__isnull=False, rendement_predit_t_ha__isnull=False,
        ).exclude(classe=Prediction.Classe.NON_FIABLE).exclude(campagne__libelle=campagne_prevision())
        if pcode := request.query_params.get("pcode"):
            lignes = lignes.filter(gouvernorat__pcode=pcode)
        officiel = set(RendementHistorique.objects.filter(culture=culture).values_list("gouvernorat__pcode", "annee"))
        valeurs = []
        for p in lignes.select_related("gouvernorat", "campagne").order_by("campagne__date_debut", "gouvernorat__pcode"):
            annee = p.campagne.date_fin.year  # année de récolte, comme l'historique officiel
            if (p.gouvernorat.pcode, annee) not in officiel:
                valeurs.append([p.gouvernorat.pcode, annee, p.rendement_predit_t_ha, p.borne_basse_t_ha,
                                p.borne_haute_t_ha, p.version_modele])
        return Response({
            "culture": culture.code,
            "colonnes": ["pcode", "annee", "rendement_t_ha", "borne_basse_t_ha", "borne_haute_t_ha", "version_modele"],
            "valeurs": valeurs,
        })


class PredictionsGouvernoratView(APIView):
    """GET (compte obligatoire) : toutes les prévisions de la campagne à venir pour un gouvernorat (fiche région)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pcode):
        gouvernorat = get_object_or_404(Gouvernorat, pcode=pcode)
        campagne = campagne_prevision()
        sigma = sigmas()
        lignes = (
            Prediction.objects.filter(campagne__libelle=campagne)
            .filter(Q(gouvernorat=gouvernorat) | Q(gouvernorat__isnull=True))
            .select_related("culture__categorie", "gouvernorat")
            .order_by("culture__ordre", "culture__nom")
        )
        return Response({
            "pcode": gouvernorat.pcode,
            "nom": gouvernorat.nom,
            "campagne": campagne,
            "seuils": SEUILS,
            "predictions": [
                {"culture": infos_culture(p.culture), **presenter(p, sigma.get(p.culture.code))} for p in lignes
            ],
        })


class EstimationView(APIView):
    """
    Formulaire agriculteur (compte obligatoire) : interroge le modèle de la culture pour un cas précis.
    GET  : cultures et gouvernorats où un modèle peut être lancé (pour griser les autres choix).
    POST : {culture, gouvernorat, superficie_ha?, reponses: {…}} → rendement estimé, fourchette, risque,
           production, données utilisées et hypothèses. Le service choisit le modèle (prediction.service).
    """

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"campagne": campagne_prevision(), "cultures": service.interrogeables()})

    def post(self, request):
        donnees = EstimationSerializer(data=request.data)
        donnees.is_valid(raise_exception=True)
        d = donnees.validated_data
        try:
            resultat = service.estimer(d["culture"], d["gouvernorat"], d["reponses"], d.get("superficie_ha"), d["confiance"])
        except service.ReponseInvalide as e:
            return Response(e.erreurs, status=status.HTTP_400_BAD_REQUEST)
        except service.Indisponible as e:
            return Response({"disponible": False, "motif": str(e)})
        return Response({"disponible": True, "culture": infos_culture(d["culture"]), **resultat})


class FormulaireEstimationView(APIView):
    """GET (compte obligatoire) ?culture=&gouvernorat= : questions à poser, ou pourquoi le modèle n'est pas disponible."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        parametres = ParametresFormulaireSerializer(data=request.query_params)
        parametres.is_valid(raise_exception=True)
        culture, gouvernorat = parametres.validated_data["culture"], parametres.validated_data["gouvernorat"]
        return Response({
            "culture": infos_culture(culture),
            "gouvernorat": {"pcode": gouvernorat.pcode, "nom": gouvernorat.nom},
            **service.formulaire(culture, gouvernorat),
        })


class MetriquesView(APIView):
    """GET (administrateur) : scores des modèles par culture et journal du dernier import."""

    permission_classes = [IsAuthenticated, EstAdministrateur]

    def get(self, request):
        campagne = campagne_prevision()
        metriques = MetriqueModele.objects.select_related("culture").annotate(
            nombre_predictions=Count(
                "culture__predictions",
                filter=Q(culture__predictions__campagne__libelle=campagne)
                & Q(culture__predictions__rendement_predit_t_ha__isnull=False),
            )
        ).order_by("culture__ordre", "culture__nom")
        dernier = ImportPredictions.objects.first()
        return Response({
            "campagne": campagne,
            "seuils": SEUILS,
            "dernier_import": ImportPredictionsSerializer(dernier).data if dernier else None,
            "metriques": MetriqueModeleSerializer(metriques, many=True).data,
        })
