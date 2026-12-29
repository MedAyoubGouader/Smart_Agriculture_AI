"""
Lecture des prévisions importées, commune aux vues (carte, fiche région, exploitations).

- La campagne affichée est la plus récente des fichiers (aujourd'hui 2025-2026). Les campagnes passées
  présentes dans certains fichiers ne sont jamais servies : pour le passé, on montre l'historique officiel.
- `presenter` met une prévision au format de l'API ; avec une autre confiance que 80 %, la fourchette
  est recalculée à partir de sigma (prediction.calculs), sans réentraîner.
"""

from . import calculs
from .models import MetriqueModele, Prediction

# Culture de niveau « historique » : pas de modèle retenu (moins de 8 gouvernorats avec 10 ans de données
# officielles, moins de 3 années de test, ou modèle pas meilleur que la moyenne passée). Même texte que le frontend.
MESSAGE_HISTORIQUE = "Données insuffisantes pour une prévision fiable — historique officiel seulement."


def campagne_prevision():
    """Libellé de la campagne prévue (la plus récente des prévisions importées), ou None."""
    derniere = (
        Prediction.objects.order_by("-campagne__date_debut").values_list("campagne__libelle", flat=True).first()
    )
    return derniere


def sigmas():
    return dict(MetriqueModele.objects.values_list("culture__code", "ecart_type_erreur"))


def index_predictions(campagne, cultures=None):
    """{(code culture, pcode ou None si national): Prediction} pour la campagne prévue."""
    lignes = Prediction.objects.filter(campagne__libelle=campagne).select_related("culture", "gouvernorat", "campagne")
    if cultures is not None:
        lignes = lignes.filter(culture__code__in=cultures)
    return {(p.culture.code, p.gouvernorat.pcode if p.gouvernorat else None): p for p in lignes}


def trouver(index, culture, pcode):
    """Prévision du gouvernorat, sinon la valeur nationale de la culture."""
    return index.get((culture, pcode)) or index.get((culture, None))


def arrondi(valeur, chiffres=3):
    return None if valeur is None else round(valeur, chiffres)


def presenter(p, sigma=None, confiance=calculs.CONFIANCE, surface=None):
    """Dictionnaire d'API pour une prévision (fourchette recalculée si la confiance n'est pas 80 %)."""
    basse, haute = p.borne_basse_t_ha, p.borne_haute_t_ha
    if p.rendement_predit_t_ha is not None and sigma is not None and confiance != calculs.CONFIANCE:
        basse, haute = calculs.fourchette(p.rendement_predit_t_ha, sigma, confiance)
    donnees = {
        "pcode": p.gouvernorat.pcode if p.gouvernorat else None,
        "nationale": p.gouvernorat is None,
        "rendement_predit_t_ha": arrondi(p.rendement_predit_t_ha),
        "borne_basse_t_ha": arrondi(basse),
        "borne_haute_t_ha": arrondi(haute),
        "moyenne_historique_t_ha": arrondi(p.moyenne_historique_t_ha),
        "ecart_moyenne_pct": arrondi(p.ecart_moyenne_pct, 1),
        "proba_faible_rendement": arrondi(p.proba_faible_rendement),
        "classe": p.classe,
        "niveau": p.niveau,
        "version_modele": p.version_modele,
    }
    if surface is not None:
        # Production = valeurs affichées × surface (rendement et bornes à 2 décimales, comme à l'écran), pour que
        # l'agriculteur retrouve le même chiffre en refaisant la multiplication.
        production = calculs.production(arrondi(p.rendement_predit_t_ha, 2), surface)
        donnees["production_t"] = arrondi(production)
        bornes = [calculs.production(arrondi(b, 2), surface) for b in (basse, haute)]
        donnees["production_basse_t"], donnees["production_haute_t"] = (arrondi(b) for b in bornes)
    return donnees


def motif_absence(culture, p):
    """Pourquoi une exploitation n'a pas de prévision chiffrée."""
    if p is None:
        if culture.predictions.exists():
            return "Pas de prévision pour ce gouvernorat."
        return MESSAGE_HISTORIQUE
    if p.version_modele == "dattes_v1":
        return "Dattes · seul l’écart régional en pourcentage est disponible sur la carte."
    if p.rendement_predit_t_ha is None or p.classe == Prediction.Classe.NON_FIABLE:
        return "Pas de prévision fiable pour ce gouvernorat."
    return None
