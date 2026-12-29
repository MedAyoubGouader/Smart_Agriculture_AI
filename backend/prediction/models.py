"""
Prévisions des modèles (C5), importées depuis les fichiers de Colab (data/modelling/).

- Prediction : une ligne de predictions_<culture>.csv (culture × gouvernorat × campagne).
  Gouvernorat vide = valeur nationale (niveau « national »).
- MetriqueModele : une ligne de metriques_<culture>.csv (scores du modèle de la culture, sigma).
- ImportPredictions : journal des imports (date, fichiers lus), affiché dans l'espace administrateur.

Les modèles changent (ceux d'Ayoub sont temporaires) : ces tables sont vidées puis rechargées par
la commande importer_predictions, sans code propre à une culture.
"""

from django.db import models

from referentiels.models import Culture, Gouvernorat, SaisonAgricole


class Prediction(models.Model):
    class Classe(models.TextChoices):
        FAVORABLE = "favorable", "Favorable"
        INTERMEDIAIRE = "intermediaire", "Intermédiaire"
        FAIBLE = "faible", "Faible"
        NON_FIABLE = "non_fiable", "Pas de prévision fiable"

    class Niveau(models.TextChoices):
        REGIONAL = "regional", "Prévision régionale"
        REGIONAL_INDICATIF = "regional_indicatif", "Prévision régionale indicative"
        NATIONAL = "national", "Tendance nationale"

    culture = models.ForeignKey(Culture, on_delete=models.CASCADE, related_name="predictions")
    gouvernorat = models.ForeignKey(
        Gouvernorat, on_delete=models.CASCADE, related_name="predictions", null=True, blank=True,
        help_text="Vide pour une valeur nationale.",
    )
    campagne = models.ForeignKey(SaisonAgricole, on_delete=models.PROTECT, related_name="predictions")
    # Vide quand le modèle ne donne pas de prévision fiable (classe « non_fiable ») : gouvernorat en gris.
    rendement_predit_t_ha = models.FloatField("rendement prédit (t/ha)", null=True, blank=True)
    borne_basse_t_ha = models.FloatField("borne basse (t/ha)", null=True, blank=True)
    borne_haute_t_ha = models.FloatField("borne haute (t/ha)", null=True, blank=True)
    moyenne_historique_t_ha = models.FloatField("moyenne historique (t/ha)", null=True, blank=True)
    ecart_moyenne_pct = models.FloatField("écart à la moyenne (%)", null=True, blank=True)
    proba_faible_rendement = models.FloatField("probabilité de faible rendement", null=True, blank=True)
    classe = models.CharField(max_length=20, choices=Classe.choices)
    niveau = models.CharField(max_length=20, choices=Niveau.choices)
    version_modele = models.CharField("version du modèle", max_length=60)
    fichier = models.CharField("fichier source", max_length=120)

    class Meta:
        ordering = ["culture", "campagne", "gouvernorat"]
        verbose_name = "prédiction"
        verbose_name_plural = "prédictions"
        constraints = [
            # nulls_distinct=False : une seule valeur nationale par culture et campagne.
            models.UniqueConstraint(
                fields=["culture", "gouvernorat", "campagne"], name="prediction_unique", nulls_distinct=False
            ),
            models.CheckConstraint(condition=models.Q(rendement_predit_t_ha__gte=0), name="prediction_positive"),
        ]

    def __str__(self):
        lieu = self.gouvernorat.nom if self.gouvernorat else "Tunisie"
        valeur = "—" if self.rendement_predit_t_ha is None else f"{self.rendement_predit_t_ha:.2f} t/ha"
        return f"{self.culture} · {lieu} · {self.campagne} : {valeur}"


class MetriqueModele(models.Model):
    culture = models.OneToOneField(Culture, on_delete=models.CASCADE, related_name="metrique")
    version_modele = models.CharField("version du modèle", max_length=60)
    mae = models.FloatField("MAE (t/ha)")
    rmse = models.FloatField("RMSE (t/ha)")
    r2 = models.FloatField("R²")
    mae_reference = models.FloatField("MAE de la référence (t/ha)", null=True, blank=True)
    ecart_type_erreur = models.FloatField("sigma (écart-type de l'erreur, t/ha)")
    annees_test = models.CharField("années de test", max_length=40)
    fichier = models.CharField("fichier source", max_length=120)

    class Meta:
        ordering = ["culture"]
        verbose_name = "métrique de modèle"
        verbose_name_plural = "métriques des modèles"

    @property
    def bat_reference(self):
        """Le modèle fait-il mieux que la moyenne historique du gouvernorat (modèle de référence) ?"""
        return None if self.mae_reference is None else self.mae < self.mae_reference

    def __str__(self):
        return f"{self.culture} · {self.version_modele} (MAE {self.mae:.3f})"


class Deploiement(models.Model):
    """Publication web d'un modèle pour une culture. Plusieurs céréales peuvent partager le fichier."""

    culture = models.OneToOneField(Culture, on_delete=models.PROTECT, related_name="deploiement")
    version = models.CharField(max_length=60)
    profil = models.CharField(max_length=20)
    campagne = models.CharField(max_length=9)
    fichier = models.CharField(max_length=80)
    empreinte = models.CharField(max_length=64)
    parametres = models.JSONField(default=dict)
    date = models.DateTimeField(auto_now_add=True)
    auteur = models.CharField(max_length=150)


class ImportPredictions(models.Model):
    date = models.DateTimeField(auto_now_add=True)
    dossier = models.CharField(max_length=255)
    fichiers = models.JSONField(default=list)
    nombre_predictions = models.PositiveIntegerField(default=0)
    nombre_metriques = models.PositiveIntegerField(default=0)
    avertissements = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["-date"]
        verbose_name = "import de prédictions"
        verbose_name_plural = "imports de prédictions"

    def __str__(self):
        return f"Import du {self.date:%d/%m/%Y %H:%M} ({self.nombre_predictions} prédictions)"
