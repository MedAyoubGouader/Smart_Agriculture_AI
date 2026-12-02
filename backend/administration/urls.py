from django.urls import path

from .views import TableauDeBordAdminView

app_name = "administration"

# domain.com/api/administration/...
urlpatterns = [
    path("tableau-de-bord/", TableauDeBordAdminView.as_view(), name="tableau_de_bord"),
]
