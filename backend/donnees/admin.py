from django.contrib import admin

from .models import RendementHistorique


@admin.register(RendementHistorique)
class RendementHistoriqueAdmin(admin.ModelAdmin):
    list_display = ("culture", "gouvernorat", "campagne", "rendement_t_ha", "superficie_ha", "production_t", "source")
    list_filter = ("culture", "gouvernorat")
    search_fields = ("culture__code", "gouvernorat__nom", "gouvernorat__pcode")
    list_select_related = ("culture", "gouvernorat", "campagne")
