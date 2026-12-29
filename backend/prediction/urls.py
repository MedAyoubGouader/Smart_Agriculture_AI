from django.urls import path

from . import views

app_name = "prediction"

urlpatterns = [
    path("catalogue/", views.CatalogueView.as_view(), name="catalogue"),
    path("carte/", views.CartePredictionView.as_view(), name="carte"),
    path("passees/", views.EstimationsPasseesView.as_view(), name="passees"),
    path("gouvernorats/<str:pcode>/", views.PredictionsGouvernoratView.as_view(), name="gouvernorat"),
    path("metriques/", views.MetriquesView.as_view(), name="metriques"),
    path("deploiement/", views.DeploiementView.as_view(), name="deploiement"),
    path("estimation/", views.EstimationView.as_view(), name="estimation"),
    path("estimation/formulaire/", views.FormulaireEstimationView.as_view(), name="formulaire"),
]
