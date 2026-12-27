from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from referentiels.models import Gouvernorat

from .service import MeteoIndisponible, meteo_gouvernorat


class MeteoGouvernoratView(APIView):
    """GET : météo du jour et prévisions à 7 jours d'un gouvernorat (Open-Meteo, centre du gouvernorat)."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pcode):
        gouvernorat = get_object_or_404(Gouvernorat, pcode=pcode)
        try:
            meteo = meteo_gouvernorat(gouvernorat.pcode)
        except (KeyError, MeteoIndisponible):
            return Response(
                {"detail": "Météo indisponible pour le moment. Réessayez plus tard."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response({**meteo, "gouvernorat": gouvernorat.nom, "gouvernorat_ar": gouvernorat.nom_ar})
