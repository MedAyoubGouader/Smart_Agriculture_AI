"""
Comment interroger les modèles du dossier modelling/.

IMPORTANT : installer scikit-learn==1.6.1 (la version de Colab).
Avec une autre version, le modèle céréales ne se charge pas.
    pip install scikit-learn==1.6.1 pandas joblib

Lancer :  python interroger_modeles.py
"""
import json
from pathlib import Path

import joblib
import pandas as pd

DOSSIER = Path(__file__).resolve().parent
MODELE = DOSSIER / "modele"


# ---------------------------------------------------------------------------
# 1) MODÈLE CÉRÉALES (Hajer) : blé dur, blé tendre, orge
# ---------------------------------------------------------------------------
modele_cereales = joblib.load(MODELE / "modele_cereales_v1.joblib")
COLONNES_CEREALES = list(modele_cereales.feature_names_in_)   # l'ordre exact attendu


def predire_cereale(entree: dict) -> float:
    """entree = dictionnaire avec les 12 colonnes de COLONNES_CEREALES."""
    x = pd.DataFrame([entree])[COLONNES_CEREALES]
    return float(modele_cereales.predict(x)[0])


exemple_cereale = {
    "culture": "ble_dur",                 # ble_dur | ble_tendre | orge
    "pluie_automne": 257.54,              # mm, sept+oct+nov de l'année d'avant
    "pluie_hiver": 170.02,                # mm, déc (année d'avant) + jan + fév
    "pluie_printemps": 217.76,            # mm, mars + avril + mai
    "pluie_campagne": 645.32,             # mm, de septembre à mai
    "temp_moy_printemps": 15.99,          # °C, moyenne de mars à mai
    "temp_max_printemps": 34.78,          # °C, maximum d'avril-mai
    "humidite_sol_hiver_printemps": 0.565,  # 0 à 1, moyenne janvier à avril
    "nb_mois_secs": 0,                    # nombre de mois de nov à avril avec < 20 mm
    "part_irriguee": 0.267,               # 0 à 1, part de la surface irriguée
    "moyenne_historique": 1.715,          # t/ha, rendement moyen passé du gouvernorat
    "annee": 2020,                        # année de récolte
}
print("Céréales - blé dur, Jendouba 2020 :", round(predire_cereale(exemple_cereale), 2), "t/ha (vrai : 2,13)")


# ---------------------------------------------------------------------------
# 2) MODÈLES D'AYOUB : 15 cultures
#    Les colonnes attendues sont dans registre_ayoub.json -> "variables"
# ---------------------------------------------------------------------------
registre = json.loads((MODELE / "registre_ayoub.json").read_text(encoding="utf-8"))


def predire_ayoub(culture: str, entree: dict) -> float:
    infos = registre[culture]
    modele = joblib.load(DOSSIER / infos["fichier_modele"])
    x = pd.DataFrame([entree])[infos["variables"]]
    return max(0.0, float(modele.predict(x)[0]))


exemple_olive = {
    "gouvernorat": "Sfax",           # nom en français, avec accents (Béja, Gabès, Médenine...)
    "regime": "irrigue",             # irrigue | pluvial | tous_regimes
    "densite_arbres_ha": 200.0,      # nombre d'arbres / surface
    "alternance_biennale": 0,        # 1 si année paire, 0 si impaire
    "rendement_n_1_t_ha": 1.2,       # t/ha de l'année d'avant
    "moyenne_passee_t_ha": 1.1,      # t/ha, moyenne des 3 dernières années
    "nb_annees_moyenne": 3,
    "pluie_n_1_mm": 250.0,           # pluie totale de l'année d'avant
    "temperature_n_1_c": 20.0,       # température moyenne de l'année d'avant
    "temperature_ete_n_1_c": 28.0,   # température moyenne de l'été d'avant
}
print("Ayoub - olive à huile, Sfax :", round(predire_ayoub("olive_huile", exemple_olive), 2), "t/ha")

# Entrées toutes prêtes pour 2026 : registre[culture]["contextes"][...]["variables_2026"]
ctx = next(iter(registre["tomate"]["contextes"].values()))
print("Ayoub - tomate,", ctx["gouvernorat"], ":", round(predire_ayoub("tomate", ctx["variables_2026"]), 2), "t/ha")
