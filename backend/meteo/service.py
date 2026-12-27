"""Météo des gouvernorats lue chez Open-Meteo (gratuit, sans clé).

On envoie seulement les coordonnées du centre du gouvernorat, jamais une donnée de l'utilisateur.
La réponse est gardée 30 minutes en cache : ouvrir le tableau de bord ne rappelle pas Open-Meteo à chaque fois.
Ce module sert au tableau de bord et servira à l'assistant agricole (prévisions des 7 jours).
"""

import json
import logging
from functools import lru_cache
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

URL = "https://api.open-meteo.com/v1/forecast"
DUREE_CACHE = 30 * 60  # secondes
DELAI_RESEAU = 8  # secondes
NOMBRE_JOURS = 7
SOURCE = "Open-Meteo (prévision)"

VARIABLES_ACTUELLES = "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m,is_day"
VARIABLES_JOUR = (
    "weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,precipitation_probability_max,"
    "wind_speed_10m_max,wind_gusts_10m_max,et0_fao_evapotranspiration"
)

# Seuils des alertes agricoles (indicatifs, modifiables ici sans toucher au reste).
SEUIL_GEL_C = 0  # température minimale <= 0 °C
SEUIL_CHALEUR_C = 35  # température maximale >= 35 °C
SEUIL_FORTE_PLUIE_MM = 20  # pluie du jour >= 20 mm
SEUIL_VENT_KMH = 50  # vent moyen maximal >= 50 km/h
SEUIL_RAFALES_KMH = 70  # ou rafales >= 70 km/h


class MeteoIndisponible(Exception):
    """Open-Meteo injoignable ou réponse inattendue."""


# ---- Codes météo OMM (WMO) utilisés par Open-Meteo → description et icône -------------------------
def decrire(code):
    if code is None:
        return "Inconnu", "nuageux"
    if code == 0:
        return "Ciel dégagé", "soleil"
    if code in (1, 2):
        return "Peu nuageux", "peu_nuageux"
    if code == 3:
        return "Couvert", "nuageux"
    if code in (45, 48):
        return "Brouillard", "brouillard"
    if 51 <= code <= 57:
        return "Bruine", "pluie"
    if 61 <= code <= 67:
        return "Pluie", "pluie"
    if 71 <= code <= 77 or code in (85, 86):
        return "Neige", "neige"
    if 80 <= code <= 82:
        return "Averses", "pluie"
    if code >= 95:
        return "Orage", "orage"
    return "Nuageux", "nuageux"


# ---- Centre de chaque gouvernorat (calculé une fois depuis le GeoJSON statique) --------------------
def _aire_et_centre(anneau):
    """Aire (signée) et centre de gravité d'un anneau de points [lon, lat] (formule du lacet)."""
    aire = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(anneau, anneau[1:] + anneau[:1]):
        f = x1 * y2 - x2 * y1
        aire += f
        cx += (x1 + x2) * f
        cy += (y1 + y2) * f
    aire /= 2
    if not aire:
        return 0.0, anneau[0]
    return aire, (cx / (6 * aire), cy / (6 * aire))


@lru_cache(maxsize=1)
def centres():
    """{pcode: (latitude, longitude)} : centre du plus grand morceau du gouvernorat (îles ignorées)."""
    with open(settings.DATA_DIR / "geo" / "gouvernorats.geojson", encoding="utf-8") as f:
        geo = json.load(f)
    resultat = {}
    for feature in geo["features"]:
        geometrie = feature["geometry"]
        polygones = [geometrie["coordinates"]] if geometrie["type"] == "Polygon" else geometrie["coordinates"]
        anneaux = [[tuple(p[:2]) for p in polygone[0]] for polygone in polygones]
        _, (lon, lat) = max((_aire_et_centre(a) for a in anneaux), key=lambda r: abs(r[0]))
        resultat[feature["properties"]["pcode"]] = (round(lat, 4), round(lon, 4))
    return resultat


# ---- Appel à Open-Meteo ---------------------------------------------------------------------------
def telecharger(latitude, longitude):
    """Réponse JSON brute d'Open-Meteo (remplacée par une fausse réponse dans les tests)."""
    parametres = urlencode({
        "latitude": latitude,
        "longitude": longitude,
        "current": VARIABLES_ACTUELLES,
        "daily": VARIABLES_JOUR,
        "timezone": settings.TIME_ZONE,
        "forecast_days": NOMBRE_JOURS,
        "wind_speed_unit": "kmh",
    })
    requete = Request(f"{URL}?{parametres}", headers={"User-Agent": "SmartAgricultureAI/1.0"})
    with urlopen(requete, timeout=DELAI_RESEAU) as reponse:
        return json.load(reponse)


def _arrondi(valeur, chiffres=1):
    if valeur is None:
        return None
    return round(valeur) if chiffres == 0 else round(valeur, chiffres)


def alertes(jour):
    """Alertes agricoles simples d'une journée de prévision (seuils indicatifs ci-dessus)."""
    liste = []
    if jour["temp_min_c"] is not None and jour["temp_min_c"] <= SEUIL_GEL_C:
        liste.append({
            "code": "gel",
            "message": f"Risque de gel (min. {jour['temp_min_c']:g} °C) : protéger les jeunes plants et les cultures sensibles.",
        })
    if jour["temp_max_c"] is not None and jour["temp_max_c"] >= SEUIL_CHALEUR_C:
        liste.append({
            "code": "chaleur",
            "message": f"Forte chaleur ({jour['temp_max_c']:g} °C) : irriguer tôt le matin ou le soir, "
                       "éviter les traitements aux heures chaudes.",
        })
    if jour["pluie_mm"] is not None and jour["pluie_mm"] >= SEUIL_FORTE_PLUIE_MM:
        liste.append({
            "code": "forte_pluie",
            "message": f"Fortes pluies prévues ({jour['pluie_mm']:g} mm) : reporter les traitements et les apports d'engrais.",
        })
    vent, rafales = jour["vent_max_kmh"] or 0, jour["rafales_max_kmh"] or 0
    if vent >= SEUIL_VENT_KMH or rafales >= SEUIL_RAFALES_KMH:
        liste.append({
            "code": "vent",
            "message": f"Vent fort (rafales jusqu'à {max(vent, rafales):g} km/h) : éviter les traitements et l'irrigation par aspersion.",
        })
    return liste


def transformer(brut):
    """Réponse d'Open-Meteo → format de l'API (noms en français, valeurs arrondies, alertes)."""
    actuel, jour = brut["current"], brut["daily"]
    description, icone = decrire(actuel.get("weather_code"))
    if icone in ("soleil", "peu_nuageux") and actuel.get("is_day") == 0:
        icone += "_nuit"
    jours = []
    for i, date in enumerate(jour["time"]):
        desc_jour, icone_jour = decrire(jour["weather_code"][i])
        j = {
            "date": date,
            "description": desc_jour,
            "icone": icone_jour,
            "temp_min_c": _arrondi(jour["temperature_2m_min"][i]),
            "temp_max_c": _arrondi(jour["temperature_2m_max"][i]),
            "pluie_mm": _arrondi(jour["precipitation_sum"][i]),
            "proba_pluie_pct": jour["precipitation_probability_max"][i],
            "vent_max_kmh": _arrondi(jour["wind_speed_10m_max"][i], 0),
            "rafales_max_kmh": _arrondi(jour["wind_gusts_10m_max"][i], 0),
            "et0_mm": _arrondi(jour["et0_fao_evapotranspiration"][i]),
        }
        j["alertes"] = alertes(j)
        jours.append(j)
    return {
        "mise_a_jour": actuel.get("time"),
        "actuel": {
            "description": description,
            "icone": icone,
            "temperature_c": _arrondi(actuel.get("temperature_2m")),
            "humidite_pct": actuel.get("relative_humidity_2m"),
            "pluie_mm": _arrondi(actuel.get("precipitation")),
            "vent_kmh": _arrondi(actuel.get("wind_speed_10m"), 0),
        },
        "jours": jours,
    }


def meteo_gouvernorat(pcode):
    """Météo actuelle et prévisions à 7 jours du centre d'un gouvernorat.

    KeyError si le pcode n'a pas de contour ; MeteoIndisponible si Open-Meteo ne répond pas.
    """
    cle = f"meteo:{pcode}"
    resultat = cache.get(cle)
    if resultat is None:
        latitude, longitude = centres()[pcode]
        try:
            resultat = transformer(telecharger(latitude, longitude))
        except (URLError, TimeoutError, OSError, ValueError, KeyError, IndexError, TypeError) as erreur:
            logger.warning("Météo indisponible pour %s : %s", pcode, erreur)
            raise MeteoIndisponible from erreur
        resultat = {"pcode": pcode, "latitude": latitude, "longitude": longitude, "source": SOURCE, **resultat}
        cache.set(cle, resultat, DUREE_CACHE)
    return resultat
