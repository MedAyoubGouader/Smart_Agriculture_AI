from django.urls import path

from . import views

app_name = "donnees"

urlpatterns = [
    path("historique/", views.HistoriqueCarteView.as_view(), name="historique"),
    path("series/", views.HistoriqueSeriesView.as_view(), name="series"),
    path("historique/<str:pcode>/", views.HistoriqueGouvernoratView.as_view(), name="historique_gouvernorat"),
]
