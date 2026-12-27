"""Assistant agricole (C6) : conversations, messages et propositions à confirmer.

Le modèle de langage ne modifie jamais le planning : il enregistre des **propositions** (plan d'une exploitation,
ou modifications de tâches) que l'agriculteur accepte ou refuse dans l'interface.
"""

from django.conf import settings
from django.db import models

from exploitations.models import Exploitation


class Conversation(models.Model):
    utilisateur = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations")
    titre = models.CharField(max_length=120, blank=True)
    # Exploitation dont on parle au départ (bouton « Générer un plan » du Planning) ; facultative.
    exploitation = models.ForeignKey(
        Exploitation, on_delete=models.SET_NULL, null=True, blank=True, related_name="conversations"
    )
    date_creation = models.DateTimeField("créée le", auto_now_add=True)
    date_modification = models.DateTimeField("modifiée le", auto_now=True)

    class Meta:
        ordering = ["-date_modification"]
        verbose_name = "conversation"
        verbose_name_plural = "conversations"

    def __str__(self):
        return self.titre or f"Conversation {self.pk}"


class Message(models.Model):
    """Un message affiché (question de l'agriculteur ou réponse de l'assistant).

    `echanges` garde les messages exacts envoyés au modèle et reçus de lui pour ce tour (appels d'outils,
    résultats, réflexion comprise) : la conversation est renvoyée telle quelle au tour suivant, sans rien réécrire.
    """

    ROLES = [("user", "Agriculteur"), ("assistant", "Assistant")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField("rôle", max_length=10, choices=ROLES)
    texte = models.TextField(blank=True)
    echanges = models.JSONField("échanges avec le modèle", default=list)
    jetons_entree = models.PositiveIntegerField("jetons en entrée", default=0)
    jetons_sortie = models.PositiveIntegerField("jetons en sortie", default=0)
    date_creation = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        ordering = ["date_creation", "id"]
        verbose_name = "message"
        verbose_name_plural = "messages"

    def __str__(self):
        return f"{self.get_role_display()} : {self.texte[:60]}"


class Proposition(models.Model):
    """Plan ou modifications de tâches proposés par l'assistant, appliqués seulement si l'agriculteur accepte."""

    TYPES = [("plan", "Plan d'une exploitation"), ("modifications", "Modifications de tâches")]
    STATUTS = [("en_attente", "En attente"), ("acceptee", "Acceptée"), ("refusee", "Refusée")]

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="propositions")
    message = models.ForeignKey(Message, on_delete=models.SET_NULL, null=True, blank=True, related_name="propositions")
    # Plan : son exploitation ; modifications : vide si elles touchent plusieurs exploitations.
    exploitation = models.ForeignKey(
        Exploitation, on_delete=models.CASCADE, null=True, blank=True, related_name="propositions"
    )
    type = models.CharField(max_length=20, choices=TYPES)
    resume = models.CharField("résumé", max_length=300, blank=True)
    # plan : {"taches": [...], "remplacer": bool} ; modifications : {"changements": [...]}
    contenu = models.JSONField(default=dict)
    statut = models.CharField(max_length=12, choices=STATUTS, default="en_attente")
    signalee = models.BooleanField("décision transmise à l'assistant", default=False)
    date_creation = models.DateTimeField("créée le", auto_now_add=True)
    date_decision = models.DateTimeField("décidée le", null=True, blank=True)

    class Meta:
        ordering = ["date_creation", "id"]
        verbose_name = "proposition"
        verbose_name_plural = "propositions"

    def __str__(self):
        cible = self.exploitation.nom if self.exploitation else "plusieurs exploitations"
        return f"{self.get_type_display()} · {cible} ({self.get_statut_display()})"
