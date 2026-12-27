from django.urls import path

from .views import AjoutPlanView, TacheDetailView, TacheListCreateView

app_name = "planning"

# domain.com/api/planning/...
urlpatterns = [
    path("taches/", TacheListCreateView.as_view(), name="taches"),
    path("taches/<int:pk>/", TacheDetailView.as_view(), name="tache"),
    path("plans/", AjoutPlanView.as_view(), name="ajout_plan"),
]
