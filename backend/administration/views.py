from datetime import timedelta

from django.db.models import Count, Q, Sum
from prediction import service
from django.db.models.functions import TruncMonth
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from comptes.models import Utilisateur
from core.permissions import EstAdministrateur
from exploitations.models import Exploitation

NB_MOIS = 12


def douze_derniers_mois(aujourdhui):
    """Premiers jours des 12 derniers mois, du plus ancien au mois en cours."""
    annee, mois = aujourdhui.year, aujourdhui.month
    debuts = []
    for _ in range(NB_MOIS):
        debuts.append((annee, mois))
        mois -= 1
        if mois == 0:
            annee, mois = annee - 1, 12
    return list(reversed(debuts))


class TableauDeBordAdminView(APIView):
    """GET : statistiques de la plateforme pour le tableau de bord administrateur (aggregate / annotate)."""

    permission_classes = [IsAuthenticated, EstAdministrateur]

    def get(self, request):
        maintenant = timezone.localtime()
        agriculteurs = Utilisateur.objects.filter(role=Utilisateur.Role.AGRICULTEUR)
        actifs = service.codes_actifs()
        exploitations = Exploitation.objects.filter(culture__code__in=actifs)
        totaux = exploitations.aggregate(
            nombre=Count("id"),
            surface=Sum("superficie_ha"),
            gouvernorats=Count("gouvernorat", distinct=True),
        )

        # Inscriptions d'agriculteurs par mois (les mois sans inscription valent 0).
        mois = douze_derniers_mois(maintenant)
        debut = maintenant.replace(year=mois[0][0], month=mois[0][1], day=1, hour=0, minute=0, second=0, microsecond=0)
        comptes_par_mois = {
            (m["mois"].year, m["mois"].month): m["nombre"]
            for m in agriculteurs.filter(date_joined__gte=debut)
            .annotate(mois=TruncMonth("date_joined"))
            .values("mois")
            .annotate(nombre=Count("id"))
        }

        par_culture = (
            exploitations.values("culture__code", "culture__nom", "culture__categorie__code")
            .annotate(nombre=Count("id"), surface=Sum("superficie_ha"))
            .order_by("-nombre", "-surface", "culture__nom")
        )
        par_gouvernorat = (
            exploitations.values("gouvernorat__pcode", "gouvernorat__nom", "gouvernorat__nom_ar")
            .annotate(nombre=Count("id"), surface=Sum("superficie_ha"))
            .order_by("-surface", "gouvernorat__pcode")
        )
        dernieres = agriculteurs.annotate(nombre_exploitations=Count(
            "exploitations", filter=Q(exploitations__culture__code__in=actifs)
        )).order_by("-date_joined")[:5]

        return Response({
            "agriculteurs": {
                "total": agriculteurs.count(),
                "actifs": agriculteurs.filter(is_active=True).count(),
                "nouveaux_30_jours": agriculteurs.filter(date_joined__gte=maintenant - timedelta(days=30)).count(),
            },
            "administrateurs": Utilisateur.objects.filter(role=Utilisateur.Role.ADMIN).count(),
            "exploitations": {
                "total": totaux["nombre"],
                "surface_ha": float(totaux["surface"] or 0),
                "gouvernorats_couverts": totaux["gouvernorats"],
            },
            "inscriptions_par_mois": [
                {"mois": f"{a}-{m:02d}", "nombre": comptes_par_mois.get((a, m), 0)} for a, m in mois
            ],
            "par_culture": [
                {
                    "code": c["culture__code"], "nom": c["culture__nom"], "categorie": c["culture__categorie__code"],
                    "nombre": c["nombre"], "surface_ha": float(c["surface"]),
                }
                for c in par_culture
            ],
            "par_gouvernorat": [
                {
                    "pcode": g["gouvernorat__pcode"], "nom": g["gouvernorat__nom"], "nom_ar": g["gouvernorat__nom_ar"],
                    "nombre": g["nombre"], "surface_ha": float(g["surface"]),
                }
                for g in par_gouvernorat
            ],
            "dernieres_inscriptions": [
                {
                    "id": u.id, "username": u.username, "first_name": u.first_name, "last_name": u.last_name,
                    "email": u.email, "date_joined": u.date_joined, "is_active": u.is_active,
                    "nombre_exploitations": u.nombre_exploitations,
                }
                for u in dernieres
            ],
        })
