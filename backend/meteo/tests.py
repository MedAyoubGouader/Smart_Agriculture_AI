"""Tests de l'app meteo : centres des gouvernorats, transformation, alertes, cache, route (sans appel réseau)."""

from io import StringIO
from unittest import mock
from urllib.error import URLError

from django.core.cache import cache
from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from comptes.models import Utilisateur

from .service import alertes, centres, decrire


def reponse_open_meteo(**jour):
    """Fausse réponse d'Open-Meteo sur 2 jours ; `jour` remplace des valeurs du premier jour."""
    quotidien = {
        "time": ["2026-12-27", "2026-12-28"],
        "weather_code": [61, 0],
        "temperature_2m_max": [17.46, 19.0],
        "temperature_2m_min": [6.04, 8.0],
        "precipitation_sum": [4.23, 0.0],
        "precipitation_probability_max": [80, None],
        "wind_speed_10m_max": [21.4, 15.0],
        "wind_gusts_10m_max": [38.6, 30.0],
        "et0_fao_evapotranspiration": [1.84, 2.1],
    }
    for cle, valeur in jour.items():
        quotidien[cle][0] = valeur
    return {
        "current": {
            "time": "2026-12-27T10:00", "temperature_2m": 14.26, "relative_humidity_2m": 71,
            "precipitation": 0.2, "weather_code": 1, "wind_speed_10m": 12.4, "is_day": 1,
        },
        "daily": quotidien,
    }


class ServiceMeteoTests(APITestCase):
    def test_centres_dans_les_gouvernorats(self):
        c = centres()
        self.assertEqual(len(c), 24)
        # Tunisie : latitude 30-38, longitude 7-12 ; Tunis au nord de Sfax, Tataouine le plus au sud.
        for lat, lon in c.values():
            self.assertTrue(30 < lat < 38 and 7 < lon < 12)
        self.assertGreater(c["TN11"][0], c["TN34"][0])
        self.assertEqual(min(c, key=lambda p: c[p][0]), "TN53")

    def test_codes_meteo(self):
        self.assertEqual(decrire(0), ("Ciel dégagé", "soleil"))
        self.assertEqual(decrire(63)[1], "pluie")
        self.assertEqual(decrire(95)[1], "orage")
        self.assertEqual(decrire(None)[0], "Inconnu")

    def test_alertes(self):
        calme = {"temp_min_c": 5, "temp_max_c": 20, "pluie_mm": 2, "vent_max_kmh": 20, "rafales_max_kmh": 40}
        self.assertEqual(alertes(calme), [])
        codes = [a["code"] for a in alertes({**calme, "temp_min_c": -1, "pluie_mm": 25, "rafales_max_kmh": 75})]
        self.assertEqual(codes, ["gel", "forte_pluie", "vent"])
        self.assertEqual([a["code"] for a in alertes({**calme, "temp_max_c": 38})], ["chaleur"])
        # Valeurs manquantes : pas d'alerte, pas d'erreur.
        self.assertEqual(alertes(dict.fromkeys(calme)), [])


class RouteMeteoTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.utilisateur = Utilisateur.objects.create_user("amine", "amine@example.com", "Champ!Violet_7294")

    def setUp(self):
        cache.clear()
        self.client.force_authenticate(self.utilisateur)
        self.url = reverse("meteo:gouvernorat", args=["TN31"])

    def test_connexion_obligatoire(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)

    @mock.patch("meteo.service.telecharger", return_value=reponse_open_meteo())
    def test_meteo_du_jour(self, telecharger):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        d = response.data
        self.assertEqual((d["pcode"], d["gouvernorat"]), ("TN31", "Sousse"))
        self.assertEqual(d["actuel"], {
            "description": "Peu nuageux", "icone": "peu_nuageux", "temperature_c": 14.3,
            "humidite_pct": 71, "pluie_mm": 0.2, "vent_kmh": 12,
        })
        self.assertEqual(len(d["jours"]), 2)
        aujourdhui = d["jours"][0]
        self.assertEqual((aujourdhui["temp_min_c"], aujourdhui["temp_max_c"], aujourdhui["pluie_mm"]), (6.0, 17.5, 4.2))
        self.assertEqual((aujourdhui["description"], aujourdhui["proba_pluie_pct"], aujourdhui["alertes"]), ("Pluie", 80, []))
        self.assertIsNone(d["jours"][1]["proba_pluie_pct"])
        self.assertIn("Open-Meteo", d["source"])
        # Seulement les coordonnées du centre du gouvernorat sont envoyées.
        telecharger.assert_called_once_with(*centres()["TN31"])

    @mock.patch("meteo.service.telecharger", return_value=reponse_open_meteo(temperature_2m_min=-2.0))
    def test_alerte_et_cache(self, telecharger):
        premier = self.client.get(self.url).data
        self.assertEqual(premier["jours"][0]["alertes"][0]["code"], "gel")
        self.client.get(self.url)
        telecharger.assert_called_once()  # le deuxième appel vient du cache

    def test_icone_de_nuit(self):
        brut = reponse_open_meteo()
        brut["current"]["is_day"] = 0
        with mock.patch("meteo.service.telecharger", return_value=brut):
            self.assertEqual(self.client.get(self.url).data["actuel"]["icone"], "peu_nuageux_nuit")

    def test_open_meteo_injoignable(self):
        with self.assertLogs("meteo.service", "WARNING") as journal:
            for erreur in (URLError("réseau"), TimeoutError(), ValueError("JSON")):
                cache.clear()
                with mock.patch("meteo.service.telecharger", side_effect=erreur):
                    response = self.client.get(self.url)
                self.assertEqual(response.status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
                self.assertIn("indisponible", response.data["detail"])
            with mock.patch("meteo.service.telecharger", return_value={"current": {}}):
                self.assertEqual(self.client.get(self.url).status_code, status.HTTP_503_SERVICE_UNAVAILABLE)
        self.assertEqual(len(journal.output), 4)

    def test_gouvernorat_inconnu(self):
        response = self.client.get(reverse("meteo:gouvernorat", args=["TN99"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
