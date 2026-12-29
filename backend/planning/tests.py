"""Tests de l'app planning : droits (chacun ses tâches), validation, ajout d'un plan avec ou sans remplacement."""

from io import StringIO

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from comptes.models import Utilisateur
from exploitations.models import Exploitation
from referentiels.models import Culture, Gouvernorat

from .models import Tache


@patch("prediction.service.codes_actifs", new=lambda: ["ble_dur"])
class PlanningTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.amine = Utilisateur.objects.create_user("amine", "amine@example.com", "Champ!Violet_7294")
        cls.salma = Utilisateur.objects.create_user("salma", "salma@example.com", "Champ!Violet_7294")
        ble, beja = Culture.objects.get(code="ble_dur"), Gouvernorat.objects.get(pcode="TN21")
        cls.ferme = Exploitation.objects.create(proprietaire=cls.amine, nom="Ferme Béja", superficie_ha=5, gouvernorat=beja, culture=ble)
        cls.autre_ferme = Exploitation.objects.create(proprietaire=cls.amine, nom="Ferme 2", superficie_ha=2, gouvernorat=beja, culture=ble)
        cls.ferme_salma = Exploitation.objects.create(proprietaire=cls.salma, nom="Ferme Salma", superficie_ha=3, gouvernorat=beja, culture=ble)
        cls.tache_salma = Tache.objects.create(exploitation=cls.ferme_salma, titre="Semer", type="semis", date="2026-12-01")

    def setUp(self):
        self.client.force_authenticate(self.amine)
        self.url = reverse("planning:taches")

    def test_connexion_obligatoire(self):
        self.client.force_authenticate(None)
        for url in (self.url, reverse("planning:ajout_plan"), reverse("planning:tache", args=[self.tache_salma.pk])):
            self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED)

    def test_creation_modification_suppression(self):
        r = self.client.post(self.url, {
            "exploitation": self.ferme.pk, "titre": "  Désherber  ", "type": "desherbage", "date": "2027-01-12",
        }, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual((r.data["titre"], r.data["source"], r.data["priorite"], r.data["faite"]), ("Désherber", "manuel", "normale", False))
        detail = reverse("planning:tache", args=[r.data["id"]])
        r = self.client.patch(detail, {"faite": True}, format="json")
        self.assertTrue(r.data["faite"])
        self.assertEqual(self.client.delete(detail).status_code, status.HTTP_204_NO_CONTENT)
        self.assertFalse(Tache.objects.filter(exploitation=self.ferme).exists())

    def test_validation(self):
        r = self.client.post(self.url, {"exploitation": self.ferme.pk, "titre": "  ", "type": "inconnu", "date": "demain"}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(r.data), {"titre", "type", "date"})
        self.assertEqual(r.data["titre"][0], "Donnez un titre à la tâche.")

    def test_chacun_ses_taches(self):
        Tache.objects.create(exploitation=self.ferme, titre="Mienne", date="2027-01-01")
        self.assertEqual([t["titre"] for t in self.client.get(self.url).data], ["Mienne"])
        detail = reverse("planning:tache", args=[self.tache_salma.pk])
        self.assertEqual(self.client.get(detail).status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.patch(detail, {"faite": True}, format="json").status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.delete(detail).status_code, status.HTTP_404_NOT_FOUND)
        # Impossible d'ajouter une tâche (ou de déplacer la sienne) sur l'exploitation d'un autre.
        r = self.client.post(self.url, {"exploitation": self.ferme_salma.pk, "titre": "X", "date": "2027-01-01"}, format="json")
        self.assertEqual(r.data["exploitation"][0], "Exploitation introuvable.")

    def test_filtre_par_exploitation(self):
        Tache.objects.create(exploitation=self.ferme, titre="A", date="2027-01-02")
        Tache.objects.create(exploitation=self.autre_ferme, titre="B", date="2027-01-01")
        self.assertEqual([t["titre"] for t in self.client.get(self.url).data], ["B", "A"])  # triées par date
        self.assertEqual([t["titre"] for t in self.client.get(self.url, {"exploitation": self.ferme.pk}).data], ["A"])

    def test_ajout_plan_et_remplacement(self):
        manuelle = Tache.objects.create(exploitation=self.ferme, titre="Ma tâche", date="2027-01-01")
        faite = Tache.objects.create(exploitation=self.ferme, titre="Déjà faite", date="2026-11-20", source="assistant", faite=True)
        ancienne = Tache.objects.create(exploitation=self.ferme, titre="Ancien plan", date="2027-02-01", source="assistant")
        ailleurs = Tache.objects.create(exploitation=self.autre_ferme, titre="Autre ferme", date="2027-02-01", source="assistant")
        plan = {
            "exploitation": self.ferme.pk, "remplacer": True,
            "taches": [
                {"titre": "Désherber", "type": "desherbage", "date": "2027-01-12", "priorite": "haute"},
                {"titre": "Apport d'azote", "type": "fertilisation", "date": "2027-01-28", "explication": "Au tallage."},
            ],
        }
        r = self.client.post(reverse("planning:ajout_plan"), plan, format="json")
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual([(t["titre"], t["source"]) for t in r.data], [("Désherber", "assistant"), ("Apport d'azote", "assistant")])
        restantes = set(Tache.objects.values_list("pk", flat=True))
        self.assertTrue({manuelle.pk, faite.pk, ailleurs.pk} <= restantes)
        self.assertNotIn(ancienne.pk, restantes)
        # Sans remplacement : on ajoute seulement.
        plan["remplacer"] = False
        self.client.post(reverse("planning:ajout_plan"), plan, format="json")
        self.assertEqual(self.ferme.taches.filter(source="assistant", faite=False).count(), 4)

    def test_ajout_plan_invalide(self):
        url = reverse("planning:ajout_plan")
        r = self.client.post(url, {"exploitation": self.ferme_salma.pk, "taches": [{"titre": "X", "date": "2027-01-01"}]}, format="json")
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("exploitation", r.data)
        r = self.client.post(url, {"exploitation": self.ferme.pk, "taches": []}, format="json")
        self.assertIn("taches", r.data)
        r = self.client.post(url, {"exploitation": self.ferme.pk, "taches": [{"titre": "", "date": "x"}]}, format="json")
        self.assertIn("taches", r.data)
        self.assertEqual(Tache.objects.filter(exploitation=self.ferme).count(), 0)

    def test_suppression_exploitation_supprime_ses_taches(self):
        Tache.objects.create(exploitation=self.autre_ferme, titre="B", date="2027-01-01")
        self.autre_ferme.delete()
        self.assertFalse(Tache.objects.filter(titre="B").exists())
