from django.contrib import admin

from .models import ImportPredictions, MetriqueModele, Prediction


@admin.register(Prediction)
class PredictionAdmin(admin.ModelAdmin):
    list_display = ("culture", "gouvernorat", "campagne", "rendement_predit_t_ha", "classe", "niveau", "version_modele")
    list_filter = ("niveau", "classe", "culture", "campagne")
    search_fields = ("culture__code", "gouvernorat__nom", "gouvernorat__pcode", "version_modele")
    list_select_related = ("culture", "gouvernorat", "campagne")


@admin.register(MetriqueModele)
class MetriqueModeleAdmin(admin.ModelAdmin):
    list_display = ("culture", "version_modele", "mae", "mae_reference", "rmse", "r2", "ecart_type_erreur", "annees_test")
    search_fields = ("culture__code", "version_modele")


@admin.register(ImportPredictions)
class ImportPredictionsAdmin(admin.ModelAdmin):
    list_display = ("date", "nombre_predictions", "nombre_metriques", "dossier")
    readonly_fields = ("date", "dossier", "fichiers", "nombre_predictions", "nombre_metriques", "avertissements")
