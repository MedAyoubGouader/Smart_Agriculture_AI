"""Tests de l'app referentiels : chargement des tables de référence et routes publiques."""

from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from .models import Categorie, Culture, Gouvernorat, SaisonAgricole


def charger():
    call_command("charger_referentiels", stdout=StringIO())


class ChargementTests(APITestCase):
    def test_chargement_complet(self):
        charger()
        self.assertEqual(Gouvernorat.objects.count(), 24)
        self.assertEqual(Categorie.objects.count(), 10)
        self.assertTrue(Culture.objects.filter(code="ble_dur", niveau=Culture.Niveau.REGIONAL).exists())
        self.assertEqual(SaisonAgricole.objects.first().libelle, "2025-2026")
        beja = Gouvernorat.objects.get(pcode="TN21")
        self.assertEqual(beja.nom, "Béja")
        self.assertIn("Beja", beja.alias)

    def test_relance_sans_doublon(self):
        charger()
        avant = (Gouvernorat.objects.count(), Culture.objects.count(), SaisonAgricole.objects.count())
        charger()
        apres = (Gouvernorat.objects.count(), Culture.objects.count(), SaisonAgricole.objects.count())
        self.assertEqual(avant, apres)


@patch("prediction.service.codes_actifs", new=lambda: ["ble_dur"])
class RoutesPubliquesTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        charger()

    def test_gouvernorats_sans_compte(self):
        response = self.client.get(reverse("referentiels:gouvernorats"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 24)
        self.assertEqual(response.data[0]["pcode"], "TN11")

    def test_gouvernorat_par_pcode(self):
        response = self.client.get(reverse("referentiels:gouvernorat", args=["TN63"]))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["nom"], "Kébili")
        response = self.client.get(reverse("referentiels:gouvernorat", args=["TN99"]))
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_cultures_avec_categorie_et_niveau(self):
        response = self.client.get(reverse("referentiels:cultures"))
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ble = next(c for c in response.data if c["code"] == "ble_dur")
        self.assertEqual(ble["categorie"], "cereales")
        self.assertEqual(ble["niveau_libelle"], "Prévision régionale")

    def test_categories_et_campagnes(self):
        self.assertEqual(len(self.client.get(reverse("referentiels:categories")).data), 10)
        campagnes = self.client.get(reverse("referentiels:campagnes")).data
        self.assertEqual(campagnes[0]["libelle"], "2025-2026")
        self.assertEqual(campagnes[0]["date_debut"], "2025-09-01")

    def test_lecture_seule(self):
        response = self.client.post(reverse("referentiels:gouvernorats"), {"pcode": "TN99"})
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)
