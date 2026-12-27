from django.db import models

from exploitations.models import Exploitation


class Tache(models.Model):
    """Tâche du planning d'une exploitation (semis, fertilisation, irrigation, traitement, récolte…).

    Ajoutée à la main par l'agriculteur, ou proposée par l'assistant puis acceptée par lui.
    Le propriétaire est celui de l'exploitation : pas de champ en double.
    """

    TYPES = [
        ("preparation", "Préparation du sol"),
        ("semis", "Semis / plantation"),
        ("fertilisation", "Fertilisation"),
        ("irrigation", "Irrigation"),
        ("desherbage", "Désherbage"),
        ("traitement", "Traitement / protection"),
        ("taille", "Taille"),
        ("observation", "Observation"),
        ("recolte", "Récolte"),
        ("autre", "Autre"),
    ]
    PRIORITES = [("haute", "Prioritaire"), ("normale", "Normale")]
    SOURCES = [("manuel", "Ajoutée par l'agriculteur"), ("assistant", "Proposée par l'assistant")]

    exploitation = models.ForeignKey(Exploitation, on_delete=models.CASCADE, related_name="taches")
    titre = models.CharField(max_length=150)
    type = models.CharField(max_length=20, choices=TYPES, default="autre")
    date = models.DateField()
    explication = models.TextField(blank=True)
    priorite = models.CharField("priorité", max_length=10, choices=PRIORITES, default="normale")
    faite = models.BooleanField(default=False)
    source = models.CharField(max_length=10, choices=SOURCES, default="manuel")
    date_creation = models.DateTimeField("créée le", auto_now_add=True)
    date_modification = models.DateTimeField("modifiée le", auto_now=True)

    class Meta:
        ordering = ["date", "id"]
        verbose_name = "tâche"
        verbose_name_plural = "tâches"

    def __str__(self):
        return f"{self.date} · {self.titre} ({self.exploitation.nom})"
