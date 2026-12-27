"""Opérations du planning partagées par l'API et par l'assistant (quand l'agriculteur accepte une proposition)."""

from django.db import transaction

from .models import Tache


@transaction.atomic
def ajouter_plan(exploitation, taches, remplacer=False):
    """Ajoute les tâches d'un plan (source « assistant ») à une exploitation.

    `taches` = liste de dicts validés (titre, type, date, explication, priorite).
    `remplacer` retire d'abord les tâches de l'assistant pas encore faites de cette exploitation
    (les tâches ajoutées à la main et les tâches faites sont toujours gardées).
    """
    if remplacer:
        exploitation.taches.filter(source="assistant", faite=False).delete()
    return Tache.objects.bulk_create(
        [Tache(exploitation=exploitation, source="assistant", faite=False, **t) for t in taches]
    )
