"""Décision de l'agriculteur sur une proposition : c'est ici, et seulement ici, que le planning change."""

from datetime import date

from django.db import transaction
from django.utils import timezone

from planning.models import Tache
from prediction import service
from planning.services import ajouter_plan


class PropositionInvalide(Exception):
    pass


@transaction.atomic
def accepter(proposition, retenues=None):
    """Applique la proposition (toutes les lignes, ou seulement les indices `retenues`). Renvoie un résumé."""
    if proposition.statut != "en_attente":
        raise PropositionInvalide("Cette proposition a déjà été traitée.")
    utilisateur = proposition.conversation.utilisateur

    if proposition.type == "plan":
        lignes = proposition.contenu.get("taches", [])
        choisies = [t for i, t in enumerate(lignes) if retenues is None or i in retenues]
        if not choisies:
            raise PropositionInvalide("Choisissez au moins une tâche.")
        if proposition.exploitation is None or proposition.exploitation.culture.code not in service.codes_actifs():
            raise PropositionInvalide("L'exploitation de ce plan n'existe plus.")
        taches = [{**t, "date": date.fromisoformat(t["date"])} for t in choisies]
        ajouter_plan(proposition.exploitation, taches, proposition.contenu.get("remplacer", False))
        resultat = f"{len(choisies)} tâche(s) ajoutée(s)"
    else:
        lignes = proposition.contenu.get("changements", [])
        choisies = [c for i, c in enumerate(lignes) if retenues is None or i in retenues]
        if not choisies:
            raise PropositionInvalide("Choisissez au moins un changement.")
        faits = 0
        for c in choisies:
            # Vérifié à nouveau au moment d'appliquer : la tâche doit toujours exister et appartenir à l'agriculteur.
            tache = Tache.objects.filter(pk=c["tache"], exploitation__proprietaire=utilisateur,
                                         exploitation__culture__code__in=service.codes_actifs()).first()
            if tache is None:
                continue
            if c["action"] == "supprimer":
                tache.delete()
            elif c["action"] == "marquer_faite":
                tache.faite = True
                tache.save(update_fields=["faite", "date_modification"])
            else:
                for champ, valeur in c["champs"].items():
                    setattr(tache, champ, date.fromisoformat(valeur) if champ == "date" else valeur)
                tache.save()
            faits += 1
        resultat = f"{faits} changement(s) appliqué(s)"

    proposition.statut = "acceptee"
    proposition.date_decision = timezone.now()
    choix = sorted(retenues) if retenues is not None else None
    proposition.contenu = {**proposition.contenu, "retenues": choix, "resultat": resultat}
    proposition.save()
    return resultat


def refuser(proposition):
    if proposition.statut != "en_attente":
        raise PropositionInvalide("Cette proposition a déjà été traitée.")
    proposition.statut = "refusee"
    proposition.date_decision = timezone.now()
    proposition.save(update_fields=["statut", "date_decision"])
