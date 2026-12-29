import io
from unittest.mock import patch

import joblib
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import override_settings
from django.urls import reverse
from rest_framework.test import APITestCase

from comptes.models import Utilisateur
from referentiels.models import Culture
from .models import Deploiement, Prediction
from .tests import DossierModelesMixin


class RegressionTest:
    feature_names_in_ = ["pluie_mm", "annee"]

    def predict(self, x):
        return [x.iloc[0]["pluie_mm"] / 100]


class PublicationsTests(DossierModelesMixin, APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=io.StringIO())
        cls.admin = Utilisateur.objects.create_user("gestion", role="admin")
        cls.agri = Utilisateur.objects.create_user("ferme")

    def setUp(self):
        self.dossier = self.dossier_modeles()
        self.importer(self.dossier)
        self.reglage = override_settings(MODELLING_DIR=self.dossier)
        self.reglage.enable()
        self.addCleanup(self.reglage.disable)
        self.client.force_authenticate(self.admin)
        self.url = reverse("prediction:deploiement")
        self.fichier = self.dossier / "modele_test.joblib"
        joblib.dump(RegressionTest(), self.fichier)
        self.sortie = self.dossier / "modele/deployes"

    def autoriser(self, code="kiwi"):
        call_command("autoriser_modele", code, str(self.fichier), stdout=io.StringIO())

    def publier(self, **autres):
        donnees = {
            "profil": "tableau", "modele": SimpleUploadedFile("kiwi.joblib", self.fichier.read_bytes()),
            "zones": SimpleUploadedFile("zones.csv", b"pcode,moyenne_historique,pluie_mm\nTN31,2,300\n"),
            "nom": "Kiwi", "code": "kiwi", "categorie": "arboriculture_fruitiere",
            "version": "kiwi_v1", "campagne": "2025-2026",
        }
        return self.client.post(self.url, {**donnees, **autres}, format="multipart")

    def actifs(self):
        return {m["culture"] for m in self.client.get(reverse("prediction:metriques")).data["metriques"]}

    def test_admin_seul_et_fichier_non_fiable(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.publier().status_code, 401)
        self.client.force_authenticate(self.agri)
        self.assertEqual(self.publier().status_code, 403)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        self.client.force_authenticate(self.admin)
        with patch("joblib.load") as charger:
            self.assertEqual(self.publier().status_code, 400)
            self.autoriser()
            self.assertEqual(self.publier(modele=SimpleUploadedFile("modifie.joblib", b"autre")).status_code, 400)
            charger.assert_not_called()
        self.assertFalse(Culture.objects.filter(code="kiwi").exists())

    def test_echecs_sans_residu(self):
        self.autoriser()
        self.assertEqual(self.publier(zones=SimpleUploadedFile("z.csv", b"pcode,moyenne_historique\nTN31,2")).status_code, 400)
        self.assertEqual(self.publier(campagne="2024-2025").status_code, 400)
        self.assertEqual(self.publier(scores=SimpleUploadedFile("s.csv", b"mae\n0")).status_code, 400)
        self.assertFalse(Culture.objects.filter(code="kiwi").exists())
        self.assertFalse(list(self.sortie.glob("*.joblib")))

    def test_publication_et_prediction(self):
        self.autoriser()
        avant = self.actifs()
        self.assertEqual(avant, {"olive_huile", "ble_dur"})
        r = self.publier()
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.actifs(), avant | {"kiwi"})
        refs = self.client.get(reverse("referentiels:cultures")).data
        self.assertEqual({c["code"] for c in refs}, avant | {"kiwi"})
        self.assertEqual(self.publier().status_code, 400)
        self.assertEqual(Deploiement.objects.count(), 1)
        self.importer(self.dossier)
        self.assertTrue(Prediction.objects.filter(culture__code="kiwi").exists())
        self.client.force_authenticate(self.agri)
        self.assertIn("kiwi", [c["code"] for c in self.client.get(reverse("prediction:catalogue")).data])
        carte = self.client.get(reverse("prediction:carte"), {"culture": "kiwi"}).data
        self.assertEqual(carte["gouvernorats"][0]["rendement_predit_t_ha"], 3)
        corps = {"culture": "kiwi", "gouvernorat": "TN31"}
        formulaire = self.client.get(reverse("prediction:formulaire"), corps).data
        self.assertEqual(formulaire["champs"][0]["defaut"], 300)
        r = self.client.post(reverse("prediction:estimation"),
                             {**corps, "reponses": {"pluie_mm": "410"}, "superficie_ha": 2}, format="json")
        self.assertEqual(r.data["production_t"], 8.2)
        self.client.force_authenticate(self.admin)
        fichier = self.sortie / Deploiement.objects.get().fichier
        fichier.write_bytes(b"fichier altere")
        self.assertNotIn("kiwi", self.actifs())
        (self.dossier / "modele/modele_v_test.joblib").unlink()
        self.assertNotIn("ble_dur", self.actifs())

    def test_selection_et_publication_locale(self):
        (self.dossier / "modele/selection.json").write_text('{"registre_test.json":["olive_huile"]}')
        self.assertEqual(self.actifs(), {"olive_huile"})
        rep = self.dossier / "a_publier"
        rep.mkdir()
        (rep / "kiwi.joblib").write_bytes(self.fichier.read_bytes())
        self.assertEqual(self.publier().status_code, 201)
        self.assertEqual(self.actifs(), {"kiwi", "olive_huile"})

    def test_modele_inactif_et_confirmation(self):
        (self.dossier / "modele/selection.json").write_text('{}')
        self.autoriser("ble_dur")
        d = {"nom": "Blé dur", "code": "ble_dur", "categorie": "cereales", "version": "ble_v2"}
        self.assertEqual(self.publier(**d).status_code, 400)
        self.assertTrue(Prediction.objects.filter(culture__code="ble_dur", version_modele="v_test").exists())
        r = self.publier(**d, remplacer=True)
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn("v_test", Deploiement.objects.get().parametres["archive"])
        self.assertEqual(self.actifs(), {"ble_dur"})

    def test_publication_scores_et_culture_existante(self):
        self.autoriser("melon")
        scores = b"mae,rmse,r2,ecart_type_erreur,annees_test\n0.2,0.3,0.5,0.3,2025\n"
        r = self.publier(code="melon", nom="Melon", version="melon_v1", categorie="maraichage",
                         scores=SimpleUploadedFile("s.csv", scores))
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Culture.objects.get(code="melon").metrique.mae, 0.2)
