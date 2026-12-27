from django.urls import path

from .views import MeteoGouvernoratView

app_name = "meteo"

# domain.com/api/meteo/...
urlpatterns = [
    path("<str:pcode>/", MeteoGouvernoratView.as_view(), name="gouvernorat"),
]
