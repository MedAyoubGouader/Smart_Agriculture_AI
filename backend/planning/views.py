from rest_framework import generics, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Tache
from prediction import service
from .serializers import AjoutPlanSerializer, TacheSerializer
from .services import ajouter_plan


class MesTachesMixin:
    """Chaque agriculteur ne voit et ne modifie que les tâches de ses exploitations."""

    serializer_class = TacheSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Tache.objects.filter(exploitation__proprietaire=self.request.user,
                                    exploitation__culture__code__in=service.codes_actifs()).select_related("exploitation")


class TacheListCreateView(MesTachesMixin, generics.ListCreateAPIView):
    """GET : mes tâches (filtre facultatif ?exploitation=<id>) ; POST : ajouter une tâche."""

    def get_queryset(self):
        taches = super().get_queryset()
        exploitation = self.request.query_params.get("exploitation")
        if exploitation and exploitation.isdigit():
            taches = taches.filter(exploitation_id=int(exploitation))
        return taches


class TacheDetailView(MesTachesMixin, generics.RetrieveUpdateDestroyAPIView):
    """GET / PATCH / PUT / DELETE d'une de mes tâches (celle d'un autre : 404)."""


class AjoutPlanView(APIView):
    """POST : ajouter un plan (plusieurs tâches) à une de mes exploitations, en remplaçant ou non l'ancien."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = AjoutPlanSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        taches = ajouter_plan(d["exploitation"], d["taches"], d["remplacer"])
        return Response(TacheSerializer(taches, many=True).data, status=status.HTTP_201_CREATED)
