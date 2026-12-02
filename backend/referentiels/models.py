"""
Tables de référence communes à toute la plateforme (modèles d'Ayoub repris de `main`).

- Gouvernorat : identifié par son pcode (TN11…TN63), la clé de jointure de tout le projet
  (GeoJSON de la carte, données agricoles, prédictions). Les contours restent dans les fichiers
  GeoJSON statiques du frontend : pas de géométrie en base.
- Categorie / Culture : chaque culture appartient à une catégorie (repli d'affichage) et a un niveau
  de prédiction. Les codes de culture sont ceux du fichier predictions.csv du modèle (ex. ble_dur).
- SaisonAgricole : une campagne, de septembre à août (ex. 2019-2020).
"""

from django.core.exceptions import ValidationError
from django.db import models


class Gouvernorat(models.Model):
    pcode = models.CharField("code (pcode)", max_length=4, unique=True)
    nom = models.CharField(max_length=100)
    nom_ar = models.CharField("nom en arabe", max_length=100)
    region = models.CharField("région", max_length=50)
    # Orthographes rencontrées dans les sources (ex. « Manouba;Manubah;Mannouba »), pour les imports.
    alias = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["pcode"]
        verbose_name = "gouvernorat"
        verbose_name_plural = "gouvernorats"

    def __str__(self):
        return f"{self.nom} ({self.pcode})"


class Categorie(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    nom = models.CharField(max_length=100)

    class Meta:
        ordering = ["nom"]
        verbose_name = "catégorie"
        verbose_name_plural = "catégories"

    def __str__(self):
        return self.nom


class Culture(models.Model):
    class Niveau(models.TextChoices):
        REGIONAL = "regional", "Prévision régionale"
        REGIONAL_INDICATIF = "regional_indicatif", "Prévision régionale indicative"
        NATIONAL = "national", "Tendance nationale"
        HISTORIQUE = "historique", "Historique seulement"

    code = models.SlugField(max_length=40, unique=True)
    nom = models.CharField(max_length=100)
    categorie = models.ForeignKey(
        Categorie, on_delete=models.PROTECT, related_name="cultures", verbose_name="catégorie"
    )
    niveau = models.CharField(
        "niveau de prédiction", max_length=20, choices=Niveau.choices, default=Niveau.NATIONAL
    )
    ordre = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "nom"]
        verbose_name = "culture"
        verbose_name_plural = "cultures"

    def __str__(self):
        return self.nom


class SaisonAgricole(models.Model):
    libelle = models.CharField("libellé", max_length=50, unique=True)
    date_debut = models.DateField("début")
    date_fin = models.DateField("fin")

    class Meta:
        ordering = ["-date_debut"]
        verbose_name = "saison agricole"
        verbose_name_plural = "saisons agricoles"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(date_fin__gte=models.F("date_debut")),
                name="saison_fin_apres_debut",
            )
        ]

    def clean(self):
        super().clean()
        if self.date_debut and self.date_fin and self.date_fin < self.date_debut:
            raise ValidationError({"date_fin": "La fin doit suivre le début de la saison."})

    def __str__(self):
        return self.libelle
