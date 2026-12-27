"""
Service de prédiction : choisit le bon modèle selon la culture, pour le formulaire agriculteur.

La carte lit les prévisions importées des CSV (importer_predictions). Ce service, lui, interroge les modèles
.joblib pour un cas précis (irrigué ou non, saison, nombre d'arbres…). Aucun nom de culture dans le code :
les modèles sont découverts dans MODELLING_DIR à partir de leurs fichiers de description (ADAPTATEURS).
Brancher un nouveau type de modèle = ajouter un adaptateur ici, sans toucher aux vues.
"""

import logging
from pathlib import Path

from django.conf import settings

from .. import calculs
from ..models import MetriqueModele, Prediction
from ..selection import arrondi, campagne_prevision
from .base import LIBELLES, Indisponible, ReponseInvalide, manquant, modalite
from .climat_mensuel import ModeleClimatMensuel
from .registre import ModeleRegistre

__all__ = ["Indisponible", "ReponseInvalide", "estimer", "formulaire", "interrogeables", "modele_pour"]

journal = logging.getLogger(__name__)

# (fichier de description dans MODELLING_DIR, adaptateur) ; le premier qui couvre une culture l'emporte.
ADAPTATEURS = [
    ("data/variables_*.csv", ModeleClimatMensuel),
    ("modele/registre_*.json", ModeleRegistre),
]


def modeles():
    dossier = Path(settings.MODELLING_DIR)
    trouves = []
    for motif, classe in ADAPTATEURS:
        for fichier in sorted(dossier.glob(motif)):
            try:
                trouves.append(classe(fichier))
            except Exception:  # un fichier illisible ne doit pas bloquer les autres modèles
                journal.exception("Description de modèle illisible : %s", fichier)
    return trouves


def modele_pour(code):
    return next((m for m in modeles() if code in m.cultures()), None)


def annee_de_recolte(campagne):
    return int(campagne.split("-")[1])


def motif_sans_modele(culture):
    if culture.predictions.exists():
        return "Pas de modèle interrogeable pour cette culture : consultez la prévision de la carte."
    return "Pas de prévision pour cette culture : historique seulement."


def interrogeables():
    """[{culture, methode, gouvernorats}] : cultures et gouvernorats où le formulaire peut lancer un modèle."""
    vues, liste = set(), []
    for m in modeles():
        for code in sorted(m.cultures() - vues):
            vues.add(code)
            liste.append({"culture": code, "methode": m.methode, "gouvernorats": m.gouvernorats(code)})
    return liste


def formulaire(culture, gouvernorat):
    """Questions à poser pour (culture, gouvernorat), ou le motif pour lequel le modèle n'est pas disponible."""
    reponse = {"campagne": campagne_prevision(), "disponible": False, "motif": None, "methode": None, "champs": []}
    modele = modele_pour(culture.code)
    if modele is None:
        return {**reponse, "motif": motif_sans_modele(culture)}
    try:
        champs = modele.formulaire(culture.code, gouvernorat)
    except Indisponible as e:
        return {**reponse, "methode": modele.methode, "motif": str(e)}
    return {**reponse, "disponible": True, "methode": modele.methode, "champs": [c.en_dict() for c in champs]}


def _entrees(entree):
    """Variables d'entrée montrées à l'agriculteur (« Données utilisées par le modèle »)."""
    lignes = []
    for nom, valeur in entree.valeurs.items():
        if nom in ("culture", "gouvernorat"):
            continue
        libelle, unite, periode = LIBELLES.get(nom, (nom.replace("_", " ").capitalize(), "", ""))
        texte = isinstance(valeur, str)
        lignes.append({
            "nom": nom, "libelle": libelle, "unite": "" if texte else unite, "periode": periode,
            "valeur": modalite(valeur) if texte else (None if manquant(valeur) else arrondi(float(valeur))),
            "normale": None if manquant(entree.normales.get(nom)) else arrondi(entree.normales[nom]),
        })
    return lignes


def estimer(culture, gouvernorat, reponses=None, superficie=None, confiance=calculs.CONFIANCE):
    """Interroge le modèle de la culture pour un cas précis ; mêmes calculs que la carte autour de la valeur."""
    campagne = campagne_prevision()
    if not campagne:
        raise Indisponible("Aucune prévision importée : lancez la commande d'import.")
    modele = modele_pour(culture.code)
    if modele is None:
        raise Indisponible(motif_sans_modele(culture))
    entree = modele.entree(culture.code, gouvernorat, reponses or {}, superficie, annee_de_recolte(campagne))
    rendement = modele.predire(culture.code, entree)

    metrique = MetriqueModele.objects.filter(culture=culture).first()
    sigma = metrique.ecart_type_erreur if metrique else None
    carte = Prediction.objects.filter(culture=culture, gouvernorat=gouvernorat, campagne__libelle=campagne).first()
    moyenne = carte.moyenne_historique_t_ha if carte and carte.moyenne_historique_t_ha else None
    if moyenne is None and not manquant(entree.valeurs.get("moyenne_historique")):
        moyenne = entree.valeurs["moyenne_historique"]

    basse, haute = calculs.fourchette(rendement, sigma, confiance) if sigma is not None else (None, None)
    surface = float(superficie) if superficie else None
    # Production = rendement affiché × surface : on part des valeurs à 2 décimales, comme à l'écran, pour que
    # l'agriculteur retrouve le même chiffre en refaisant la multiplication.
    production = [calculs.production(arrondi(v, 2), surface) for v in (rendement, basse, haute)]
    return {
        "campagne": campagne,
        "gouvernorat": {"pcode": gouvernorat.pcode, "nom": gouvernorat.nom},
        "contexte": entree.contexte,
        "methode": modele.methode,
        "version_modele": metrique.version_modele if metrique else (carte.version_modele if carte else ""),
        "niveau": carte.niveau if carte else culture.niveau,
        "confiance": confiance,
        "sigma": arrondi(sigma),
        "mae": arrondi(metrique.mae) if metrique else None,
        "rendement_predit_t_ha": arrondi(rendement),
        "borne_basse_t_ha": arrondi(basse),
        "borne_haute_t_ha": arrondi(haute),
        "moyenne_historique_t_ha": arrondi(moyenne),
        "ecart_moyenne_pct": arrondi(calculs.ecart_moyenne(rendement, moyenne), 1),
        "proba_faible_rendement": arrondi(calculs.proba_faible(rendement, moyenne, sigma)) if sigma is not None else None,
        "classe": calculs.classe(rendement, moyenne),
        "superficie_ha": surface,
        "production_t": arrondi(production[0]),
        "production_basse_t": arrondi(production[1]),
        "production_haute_t": arrondi(production[2]),
        "prevision_carte_t_ha": arrondi(carte.rendement_predit_t_ha) if carte else None,
        "huile": _huile(modele.taux_huile(culture.code), rendement, production),
        "entrees": _entrees(entree),
        "hypotheses": entree.hypotheses,
    }


DENSITE_HUILE = 0.916  # kg/L : densité de l'huile d'olive, pour passer des tonnes aux litres


def _huile(taux_pct, rendement, production):
    """Équivalent huile (olivier à huile) : récolte × taux d'extraction ; None si la culture n'est pas concernée."""
    if not taux_pct:
        return None
    part = taux_pct / 100
    tonnes = [None if p is None else p * part for p in production]
    return {
        "taux_pct": taux_pct,
        "t_ha": arrondi(rendement * part),
        "tonnes": arrondi(tonnes[0]),
        "tonnes_basse": arrondi(tonnes[1]),
        "tonnes_haute": arrondi(tonnes[2]),
        "litres": None if tonnes[0] is None else round(tonnes[0] * 1000 / DENSITE_HUILE),
    }
