"""
Calculs autour d'une prévision (simples formules, pas des modèles).

Les fichiers de Colab contiennent déjà ces valeurs ; les refaire ici permet de changer un seuil
(ex. fourchette à 90 % au lieu de 80 %) sans réentraîner. sigma = ecart_type_erreur de la culture
(fichier metriques_<culture>.csv) : l'erreur du modèle suit une loi normale d'écart-type sigma.
"""

from math import isfinite

from scipy.stats import norm

CONFIANCE = 0.80  # fourchette à 80 % : prediction ± 1,2816 × sigma
SEUIL_FAIBLE = 0.80  # « faible rendement » = moins de 80 % de la moyenne historique du gouvernorat
SEUIL_CLASSE_PCT = 10.0  # écart > +10 % : favorable ; < -10 % : faible ; sinon intermédiaire

FAVORABLE, INTERMEDIAIRE, FAIBLE, NON_FIABLE = "favorable", "intermediaire", "faible", "non_fiable"


def coefficient(confiance=CONFIANCE):
    """Nombre de sigmas de part et d'autre de la prévision pour une fourchette bilatérale (0,80 → 1,2816)."""
    if not 0 < confiance < 1:
        raise ValueError("La confiance doit être comprise entre 0 et 1 (ex. 0.8).")
    return float(norm.ppf(0.5 + confiance / 2))


def fourchette(prediction, sigma, confiance=CONFIANCE):
    """(borne basse, borne haute) : la valeur réelle a `confiance` chances d'être dedans. Jamais négatif."""
    marge = coefficient(confiance) * sigma
    return max(0.0, prediction - marge), prediction + marge


def proba_faible(prediction, moyenne, sigma, seuil=SEUIL_FAIBLE):
    """Probabilité que le rendement réel soit sous `seuil` × moyenne historique (None sans moyenne)."""
    if moyenne is None:
        return None
    limite = seuil * moyenne
    if sigma <= 0:
        return 1.0 if prediction < limite else 0.0
    return float(norm.cdf(limite, loc=prediction, scale=sigma))


def ecart_moyenne(prediction, moyenne):
    """Écart de la prévision à la moyenne historique du gouvernorat, en %."""
    if not moyenne:
        return None
    return (prediction - moyenne) / moyenne * 100


def classe(prediction, moyenne, seuil_pct=SEUIL_CLASSE_PCT):
    """favorable / intermediaire / faible par rapport à la moyenne du même gouvernorat ; non_fiable sans moyenne."""
    ecart = ecart_moyenne(prediction, moyenne)
    if ecart is None or not isfinite(ecart):
        return NON_FIABLE
    if ecart > seuil_pct:
        return FAVORABLE
    if ecart < -seuil_pct:
        return FAIBLE
    return INTERMEDIAIRE


def production(rendement, surface):
    """Production estimée (t) = rendement prédit (t/ha) × surface saisie (ha) ; None si l'un manque."""
    if rendement is None or surface is None:
        return None
    return float(rendement) * float(surface)
