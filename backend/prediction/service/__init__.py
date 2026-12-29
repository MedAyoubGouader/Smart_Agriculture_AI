"""
Service de prédiction : choisit le bon modèle selon la culture, pour le formulaire agriculteur.

La carte lit les prévisions importées des CSV (importer_predictions). Ce service, lui, interroge les modèles
.joblib pour un cas précis (irrigué ou non, saison, nombre d'arbres…). Aucun nom de culture dans le code :
les modèles sont découverts dans MODELLING_DIR à partir de leurs fichiers de description (ADAPTATEURS).
Brancher un nouveau type de modèle = ajouter un adaptateur ici, sans toucher aux vues.
"""

import hashlib
import json
import logging
from pathlib import Path
from threading import Lock

from django.conf import settings
from django.core.cache import cache

from referentiels.models import Culture, Gouvernorat

from .. import calculs
from ..models import Deploiement, MetriqueModele, Prediction
from ..selection import arrondi, campagne_prevision
from .base import LIBELLES, Indisponible, ReponseInvalide, appeler_lot, charger_modele, manquant, modalite
from .climat_mensuel import ModeleClimatMensuel
from .publication import adaptateur
from .registre import ModeleRegistre
from .saisonnier import ModeleSaisonnier

__all__ = ["Indisponible", "ReponseInvalide", "estimer", "formulaire", "interrogeables", "modele_pour"]

journal = logging.getLogger(__name__)
_verification = Lock()
ERREURS_ZONE = (Indisponible, ReponseInvalide, KeyError, ValueError, TypeError, OSError)

# (fichier de description dans MODELLING_DIR, adaptateur) ; le premier qui couvre une culture l'emporte.
ADAPTATEURS = [
    ("predictions_*.csv", ModeleSaisonnier),
    ("data/variables_*.csv", ModeleClimatMensuel),
    ("modele/registre_*.json", ModeleRegistre),
]


def modeles():
    dossier = Path(settings.MODELLING_DIR)
    trouves = []
    choix = dossier / "modele/selection.json"
    selection = json.loads(choix.read_text(encoding="utf-8-sig")) if choix.is_file() else None
    for publication in Deploiement.objects.select_related("culture"):
        try:
            modele = adaptateur(publication)
            modele.publication = publication
            trouves.append(modele)
        except (OSError, ValueError, KeyError):
            journal.exception("Configuration du modèle illisible : %s", publication.culture.code)
    for motif, classe in ADAPTATEURS:
        for fichier in sorted(dossier.glob(motif)):
            if classe is ModeleSaisonnier and selection is None:
                continue
            if selection is not None and not selection.get(fichier.name):
                continue
            try:
                modele = classe(fichier)
                if selection is not None:
                    codes = set(selection.get(fichier.name, []))
                    if isinstance(modele, ModeleRegistre):
                        modele.registre = {k: v for k, v in modele.registre.items() if k in codes}
                    else:
                        modele.lignes = {k: v for k, v in modele.lignes.items() if k[0] in codes}
                if modele.cultures():
                    trouves.append(modele)
            except Exception:  # un fichier illisible ne doit pas bloquer les autres modèles
                journal.exception("Description de modèle illisible : %s", fichier)
    return trouves


def modele_pour(code):
    return next((m for m in modeles() if code in m.cultures()), None)


def annee_de_recolte(campagne):
    return int(campagne.split("-")[1])


def motif_sans_modele(culture):
    return "Cette culture n’est pas disponible pour le moment."


def verifier_zones(modele, code, campagne, gouvernorats):
    """Tester le calcul réel par zone. Un changement de fichier invalide le cache immédiatement."""
    fichier = modele.chemin_modele(code)
    sources = [fichier]
    if modele.source != fichier and modele.source.exists():
        sources.append(modele.source)
    if isinstance(modele, ModeleClimatMensuel):
        sources.append(modele.dossier / "data/climat_mensuel.csv")
    etats = [(str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in sources]
    zones = sorted(set(modele.gouvernorats(code)) & gouvernorats.keys())
    cle = "verif:" + hashlib.sha256(repr((etats, campagne, code, zones, getattr(modele, "empreinte", None))).encode()).hexdigest()
    valides = cache.get(cle)
    if valides is not None:
        return valides
    # La carte, le formulaire et le tableau de bord peuvent s'ouvrir en même temps.
    # Un seul contrôle par fichier et culture, même en cas de requêtes simultanées.
    with _verification:
        valides = cache.get(cle)
        if valides is not None:
            return valides
        entrees = {}
        for pcode in zones:
            try:
                g = gouvernorats[pcode]
                modele.formulaire(code, g)
                entrees[pcode] = modele.entree(code, g, {}, None, annee_de_recolte(campagne))
            except ERREURS_ZONE:
                continue
        valides = _tester_entrees(modele, code, fichier, entrees)
        cache.set(cle, valides, 3600 if valides else 120)
        return valides


def _tester_entrees(modele, code, fichier, entrees):
    if entrees and isinstance(modele, (ModeleClimatMensuel, ModeleSaisonnier)):
        pipeline = charger_modele(fichier, modele.empreinte)
        try:
            appeler_lot(pipeline, list(pipeline.feature_names_in_), [e.valeurs for e in entrees.values()])
            return list(entrees)
        except Indisponible:
            # Une seule ligne incorrecte ne doit pas masquer les autres gouvernorats.
            pass
    valides = []
    for pcode, entree in entrees.items():
        try:
            modele.predire(code, entree)
            valides.append(pcode)
        except ERREURS_ZONE:
            continue
    return valides


def interrogeables():
    """Source commune à l'administration et au choix de l'agriculteur."""
    campagne = campagne_prevision()
    if not campagne:
        return []
    gouvernorats = {g.pcode: g for g in Gouvernorat.objects.all()}
    disponibles = {}
    for modele in modeles():
        for code in modele.cultures():
            disponibles.setdefault(code, modele)
    liste = []
    for culture in Culture.objects.filter(code__in=disponibles):
        code = culture.code
        modele = disponibles[code]
        publication = getattr(modele, "publication", None)
        if publication and publication.campagne != campagne:
            continue
        try:
            zones = verifier_zones(modele, code, campagne, gouvernorats)
        except (OSError, Indisponible, ValueError, TypeError, KeyError):
            continue
        if zones:
            liste.append({"culture": code, "nom": culture.nom, "methode": modele.methode, "gouvernorats": zones,
                          "prevision_publiee": isinstance(modele, ModeleSaisonnier)})
    return liste


def codes_actifs():
    return [c["culture"] for c in interrogeables()]


def formulaire(culture, gouvernorat):
    """Questions à poser pour (culture, gouvernorat), ou le motif pour lequel le modèle n'est pas disponible."""
    reponse = {"campagne": campagne_prevision(), "disponible": False, "motif": None, "methode": None, "champs": []}
    modele = modele_pour(culture.code)
    if modele is None:
        return {**reponse, "motif": motif_sans_modele(culture)}
    try:
        champs = modele.formulaire(culture.code, gouvernorat)
        if not any(c["culture"] == culture.code and gouvernorat.pcode in c["gouvernorats"]
                   for c in interrogeables()):
            raise Indisponible("Le modèle n'est pas disponible pour cette campagne dans ce gouvernorat.")
    except Indisponible as e:
        return {**reponse, "methode": modele.methode, "motif": str(e)}
    return {**reponse, "disponible": True, "methode": modele.methode, "champs": [c.en_dict() for c in champs]}


def _entrees(entree):
    """Variables d'entrée montrées à l'agriculteur (« Données utilisées par le modèle »)."""
    lignes = []
    for nom, valeur in entree.valeurs.items():
        if nom in ("culture", "gouvernorat", "pcode"):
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
    if hasattr(modele, "publication") and modele.publication.campagne != campagne:
        raise Indisponible("Ce modèle appartient à une autre campagne.")
    entree = modele.entree(culture.code, gouvernorat, reponses or {}, superficie, annee_de_recolte(campagne))
    metrique = MetriqueModele.objects.filter(culture=culture).first()
    sigma = metrique.ecart_type_erreur if metrique else None
    carte = Prediction.objects.filter(culture=culture, gouvernorat=gouvernorat, campagne__libelle=campagne).first()
    if isinstance(modele, ModeleSaisonnier):
        # Aucun paramètre de parcelle ne change la prévision régionale. On sert la
        # sortie originale du lot après contrôle du modèle pour ce gouvernorat.
        if (not carte or carte.version_modele != modele.version or not metrique
                or metrique.version_modele != modele.version
                or gouvernorat.pcode not in verifier_zones(modele, culture.code, campagne,
                                                          {g.pcode: g for g in Gouvernorat.objects.all()})):
            raise Indisponible("Prévision régionale indisponible pour cette campagne.")
        rendement = carte.rendement_predit_t_ha
        entree.hypotheses.append("Prévision du modèle publiée pour l’ensemble du gouvernorat.")
    else:
        rendement = modele.predire(culture.code, entree)
    if getattr(modele, "indice", False):
        return {
            "campagne": campagne, "gouvernorat": {"pcode": gouvernorat.pcode, "nom": gouvernorat.nom},
            "contexte": entree.contexte, "methode": modele.methode, "niveau": culture.niveau,
            "version_modele": metrique.version_modele,
            "ecart_carte_pct": carte.ecart_moyenne_pct if carte else None,
            "rendement_predit_t_ha": None, "production_t": None, "superficie_ha": None,
            "entrees": [e for e in _entrees(entree) if e["nom"] != "moyenne_historique"],
            "hypotheses": entree.hypotheses, "confiance": None,
        }
    if rendement is None:
        raise Indisponible("Rendement indisponible pour cette région.")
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
