"""
Interface commune des modèles interrogés par le formulaire agriculteur.

Chaque famille de modèles exportés depuis Colab a son « adaptateur » (une sous-classe de ModelePredictif)
qui sait : quelles cultures il couvre, quelles questions poser à l'agriculteur, comment construire la
ligne d'entrée du modèle et comment l'appeler. Les vues ne connaissent que cette interface : brancher
un nouveau type de modèle = écrire un nouvel adaptateur, sans toucher aux vues.
"""

import hashlib
import io
import math
import warnings
from dataclasses import asdict, dataclass, field
from functools import lru_cache

import joblib
import pandas as pd

# Libellés des variables d'entrée affichées à l'agriculteur (« Données utilisées par le modèle »).
# Une variable absente de ce dictionnaire est affichée avec son nom de colonne.
LIBELLES = {
    "pluie_automne": ("Pluie d'automne", "mm", "sept. à nov."),
    "pluie_hiver": ("Pluie d'hiver", "mm", "déc. à fév."),
    "pluie_printemps": ("Pluie de printemps", "mm", "mars à mai"),
    "pluie_campagne": ("Pluie de la campagne", "mm", "sept. à mai"),
    "temp_moy_printemps": ("Température moyenne de printemps", "°C", "mars à mai"),
    "temp_max_printemps": ("Température maximale de printemps", "°C", "avril-mai"),
    # unité « part » = valeur de 0 à 1, affichée en % par le frontend
    "humidite_sol_hiver_printemps": ("Humidité du sol", "part", "janv. à avril"),
    "nb_mois_secs": ("Mois secs (< 20 mm)", "mois", "nov. à avril"),
    "part_irriguee": ("Part irriguée", "part", ""),
    "saison": ("Saison", "", ""),
    "regime": ("Conduite", "", ""),
    "moyenne_historique": ("Rendement moyen du gouvernorat", "t/ha", ""),
    "annee": ("Année de récolte", "", ""),
    "rendement_n_1_t_ha": ("Rendement de l'année précédente", "t/ha", ""),
    "moyenne_passee_t_ha": ("Rendement moyen récent", "t/ha", ""),
    "nb_annees_moyenne": ("Années dans la moyenne récente", "", ""),
    "pluie_n_1_mm": ("Pluie de l'année précédente", "mm", ""),
    "temperature_n_1_c": ("Température moyenne de l'année précédente", "°C", ""),
    "temperature_ete_n_1_c": ("Température de l'été précédent", "°C", ""),
    "densite_arbres_ha": ("Densité de plantation", "arbres/ha", ""),
    "alternance_biennale": ("Année d'alternance (oliviers)", "", ""),
}

# Libellés des modalités (saison, régime…) des modèles ; valeur inconnue → affichée telle quelle.
MODALITES = {
    "irrigue": "Irrigué", "pluvial": "Pluvial (en sec)", "tous_regimes": "Irrigué et pluvial",
    "plein_champ": "Plein champ", "protege": "Sous abri", "serre": "Serre", "tunnel": "Tunnel",
    "saison": "Saison", "arriere_saison": "Arrière-saison", "primeur": "Primeur", "ete": "Été",
    "annuelle": "Annuelle", "hiver": "Hiver", "printemps": "Printemps", "automne": "Automne",
}


def modalite(valeur):
    return MODALITES.get(valeur, str(valeur).replace("_", " ").capitalize())


class Indisponible(Exception):
    """Le modèle ne peut pas être interrogé pour ce cas (le message est montré à l'agriculteur)."""


class ReponseInvalide(Exception):
    """Une réponse du formulaire est invalide : {champ: message}."""

    def __init__(self, erreurs):
        super().__init__(erreurs)
        self.erreurs = erreurs


@dataclass
class Champ:
    """Une question du formulaire (« choix » = liste d'options, « nombre » = saisie numérique)."""

    nom: str
    libelle: str
    type: str = "choix"
    options: list = field(default_factory=list)  # [{"valeur": …, "libelle": …}]
    defaut: object = None
    facultatif: bool = True
    aide: str = ""
    unite: str = ""

    def en_dict(self):
        return asdict(self)


@dataclass
class Entree:
    """Ligne d'entrée du modèle + ce qu'on en montre à l'agriculteur."""

    valeurs: dict  # colonnes exactes attendues par le modèle
    hypotheses: list = field(default_factory=list)  # phrases : valeurs supposées, données manquantes…
    normales: dict = field(default_factory=dict)  # {variable: valeur habituelle} pour comparer (facultatif)
    contexte: str = ""  # résumé du cas estimé (ex. « Saison · Irrigué »)


def manquant(valeur):
    return valeur is None or (isinstance(valeur, float) and math.isnan(valeur))


@lru_cache(maxsize=32)
def _charger(chemin, date_modification, taille, empreinte):
    # Vérifier les octets qui seront désérialisés, y compris après un redémarrage.
    source = chemin
    if empreinte:
        with open(chemin, "rb") as f:
            contenu = f.read()
        if hashlib.sha256(contenu).hexdigest() != empreinte:
            raise Indisponible("Le fichier ne correspond pas au modèle vérifié.")
        source = io.BytesIO(contenu)
    # Les modèles d'Ayoub ont été enregistrés avec scikit-learn 1.9.1 : ils se chargent en 1.6.1 et redonnent
    # exactement les prévisions des CSV (test CoherenceModelesTests), on masque donc l'avertissement de version.
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Trying to unpickle estimator")
        return joblib.load(source)


def charger_modele(chemin, empreinte=None):
    """Modèle .joblib gardé en mémoire ; rechargé automatiquement si le fichier est remplacé."""
    if not chemin.exists():
        raise Indisponible("Le fichier du modèle est absent du serveur : prévision impossible pour l'instant.")
    etat = chemin.stat()
    try:
        return _charger(str(chemin), etat.st_mtime_ns, etat.st_size, empreinte)
    except Exception as exc:
        raise Indisponible("Fichier illisible ou incompatible avec la version de scikit-learn du serveur.") from exc


def appeler_lot(modele, colonnes, lignes):
    """Prédire en une passe, dans le même ordre que les gouvernorats reçus."""
    x = pd.DataFrame([{c: math.nan if manquant(v.get(c)) else v[c] for c in colonnes}
                      for v in lignes], columns=colonnes)
    try:
        valeurs_predites = modele.predict(x)
        if len(valeurs_predites) != len(lignes):
            raise ValueError
        valeurs = [float(v) for v in valeurs_predites]
        if not all(math.isfinite(v) and v >= 0 for v in valeurs):
            raise ValueError
        return valeurs
    except Exception as exc:
        raise Indisponible("Le modèle ne produit pas un rendement valide avec ces variables.") from exc


def appeler(modele, colonnes, valeurs):
    return appeler_lot(modele, colonnes, [valeurs])[0]


class ModelePredictif:
    """Interface d'un adaptateur. `source` = fichier qui décrit le modèle (pour l'administration)."""

    methode = ""

    def __init__(self, source):
        self.source = source

    def cultures(self):
        """Codes des cultures couvertes."""
        raise NotImplementedError

    def gouvernorats(self, culture):
        """pcodes où le modèle peut être interrogé pour cette culture."""
        raise NotImplementedError

    def formulaire(self, culture, gouvernorat):
        """Liste de Champ propres au modèle (la superficie est commune et gérée à part)."""
        raise NotImplementedError

    def entree(self, culture, gouvernorat, reponses, superficie, annee):
        """Entree prête pour le modèle ; lève Indisponible ou ReponseInvalide."""
        raise NotImplementedError

    def predire(self, culture, entree):
        """Rendement estimé (t/ha)."""
        raise NotImplementedError

    def taux_huile(self, culture):
        """% d'huile extraite de la récolte (olivier à huile), ou None si la culture n'est pas concernée."""
        return None
