from django.contrib import admin
from django.urls import include, path

# Une app = un préfixe d'URL sous /api/ (ajouté quand l'app est créée)
urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/core/", include("core.urls")),
    path("api/comptes/", include("comptes.urls")),
    path("api/referentiels/", include("referentiels.urls")),
    path("api/donnees/", include("donnees.urls")),
    path("api/exploitations/", include("exploitations.urls")),
    path("api/prediction/", include("prediction.urls")),
    path("api/administration/", include("administration.urls")),
    path("api/meteo/", include("meteo.urls")),
    path("api/planning/", include("planning.urls")),
    path("api/assistant/", include("assistant.urls")),
]
