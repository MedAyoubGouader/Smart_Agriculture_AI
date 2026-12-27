"""
Données observées (C2) : rendements officiels passés, par culture × gouvernorat × année de récolte.

Rempli par la commande importer_historique à partir des fichiers de data/modelling/data/
(DGEDA, CRDA). Sert à l'historique de la carte et de la fiche région : jamais une prévision.
"""

from django.db import models

from referentiels.models import Culture, Gouvernorat, SaisonAgricole


class RendementHistorique(models.Model):
    culture = models.ForeignKey(Culture, on_delete=models.CASCADE, related_name="historique")
    gouvernorat = models.ForeignKey(Gouvernorat, on_delete=models.CASCADE, related_name="historique")
    annee = models.PositiveSmallIntegerField("année de récolte")
    campagne = models.ForeignKey(SaisonAgricole, on_delete=models.PROTECT, related_name="historique")
    superficie_ha = models.FloatField("superficie (ha)", null=True, blank=True)
    production_t = models.FloatField("production (t)", null=True, blank=True)
    rendement_t_ha = models.FloatField("rendement (t/ha)")
    source = models.CharField(max_length=100, blank=True)

    class Meta:
        ordering = ["culture", "gouvernorat", "annee"]
        verbose_name = "rendement historique"
        verbose_name_plural = "rendements historiques"
        constraints = [
            models.UniqueConstraint(fields=["culture", "gouvernorat", "annee"], name="historique_unique"),
            models.CheckConstraint(condition=models.Q(rendement_t_ha__gte=0), name="historique_rendement_positif"),
        ]

    def __str__(self):
        return f"{self.culture} · {self.gouvernorat.nom} · {self.campagne} : {self.rendement_t_ha:.2f} t/ha"
