from django.urls import path

from .views import (
    CategorieListView,
    CultureListView,
    GouvernoratDetailView,
    GouvernoratListView,
    SaisonAgricoleListView,
)

app_name = "referentiels"

# domain.com/api/referentiels/...
urlpatterns = [
    path("gouvernorats/", GouvernoratListView.as_view(), name="gouvernorats"),
    path("gouvernorats/<str:pcode>/", GouvernoratDetailView.as_view(), name="gouvernorat"),
    path("categories/", CategorieListView.as_view(), name="categories"),
    path("cultures/", CultureListView.as_view(), name="cultures"),
    path("campagnes/", SaisonAgricoleListView.as_view(), name="campagnes"),
]
