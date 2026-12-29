"""Tests de l'app administration : accès réservé et statistiques du tableau de bord."""

from datetime import timedelta
from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from comptes.models import Utilisateur
from exploitations.models import Exploitation
from referentiels.models import Culture, Gouvernorat


@patch("prediction.service.codes_actifs", new=lambda: ["ble_dur","orge"])
class TableauDeBordAdminTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.url = reverse("administration:tableau_de_bord")
        cls.admin = Utilisateur.objects.create_user("chef", role=Utilisateur.Role.ADMIN)
        cls.amine = Utilisateur.objects.create_user("amine")
        cls.salma = Utilisateur.objects.create_user("salma", is_active=False)
        # Inscrit il y a 3 mois et demi : compte dans le graphique, pas dans les « nouveaux 30 jours ».
        cls.ancien = Utilisateur.objects.create_user("ancien")
        Utilisateur.objects.filter(pk=cls.ancien.pk).update(date_joined=timezone.now() - timedelta(days=105))
        ble, orge = Culture.objects.get(code="ble_dur"), Culture.objects.get(code="orge")
        beja, kairouan = Gouvernorat.objects.get(pcode="TN21"), Gouvernorat.objects.get(pcode="TN41")
        for proprietaire, nom, gouv, culture, surface in [
            (cls.amine, "A1", beja, ble, 30), (cls.amine, "A2", kairouan, ble, 10), (cls.salma, "S1", beja, orge, 5),
        ]:
            Exploitation.objects.create(proprietaire=proprietaire, nom=nom, gouvernorat=gouv, culture=culture, superficie_ha=surface)

    def test_reserve_aux_administrateurs(self):
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.amine)
        self.assertEqual(self.client.get(self.url).status_code, status.HTTP_403_FORBIDDEN)

    def test_statistiques(self):
        self.client.force_authenticate(self.admin)
        data = self.client.get(self.url).data
        self.assertEqual(data["agriculteurs"], {"total": 3, "actifs": 2, "nouveaux_30_jours": 2})
        self.assertEqual(data["administrateurs"], 1)
        self.assertEqual(data["exploitations"], {"total": 3, "surface_ha": 45.0, "gouvernorats_couverts": 2})
        self.assertEqual(
            [(c["code"], c["nombre"], c["surface_ha"]) for c in data["par_culture"]],
            [("ble_dur", 2, 40.0), ("orge", 1, 5.0)],
        )
        self.assertEqual(
            [(g["pcode"], g["nombre"], g["surface_ha"]) for g in data["par_gouvernorat"]],
            [("TN21", 2, 35.0), ("TN41", 1, 10.0)],
        )
        self.assertEqual([u["username"] for u in data["dernieres_inscriptions"]][-1], "ancien")
        self.assertNotIn("chef", [u["username"] for u in data["dernieres_inscriptions"]])

    def test_inscriptions_par_mois(self):
        self.client.force_authenticate(self.admin)
        mois = self.client.get(self.url).data["inscriptions_par_mois"]
        self.assertEqual(len(mois), 12)
        maintenant = timezone.localtime()
        self.assertEqual(mois[-1]["mois"], f"{maintenant.year}-{maintenant.month:02d}")
        self.assertEqual(sum(m["nombre"] for m in mois), 3)  # agriculteurs seulement
        self.assertEqual(mois[-1]["nombre"], 2)
