"""
Tests de l'app prediction : calculs, import des fichiers de Colab, API (carte, fiche, métriques), exploitations,
service de prédiction (formulaire agriculteur) avec de faux modèles, et cohérence avec les vrais modèles.
"""

import csv
import hashlib
import json
import math
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch
from io import StringIO
from pathlib import Path

import joblib
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from comptes.models import Utilisateur
from donnees.models import RendementHistorique
from exploitations.models import Exploitation
from referentiels.models import Culture, Gouvernorat, SaisonAgricole

from . import calculs, service
from .management.commands.importer_predictions import COLONNES_METRIQUES, COLONNES_PREDICTIONS
from .models import ImportPredictions, MetriqueModele, Prediction
from .service.climat_mensuel import CLIMAT


def ecrire_csv(chemin, colonnes, lignes):
    with chemin.open("w", encoding="utf-8", newline="") as f:
        ecrivain = csv.writer(f)
        ecrivain.writerow(colonnes)
        ecrivain.writerows(lignes)


def ligne_prediction(culture, pcode, rendement, moyenne, classe="intermediaire", niveau="regional",
                     campagne="2025-2026", version="v_test"):
    sigma = 0.5
    if rendement == "":
        return [culture, pcode, campagne, "", "", "", "", "", "", "non_fiable", niveau, version]
    basse, haute = calculs.fourchette(rendement, sigma)
    return [culture, pcode, campagne, rendement, round(basse, 3), round(haute, 3), moyenne,
            round(calculs.ecart_moyenne(rendement, moyenne), 1) if moyenne else "",
            round(calculs.proba_faible(rendement, moyenne, sigma), 3) if moyenne else "", classe, niveau, version]


class DossierModellingMixin:
    """Crée un faux dossier data/modelling (mêmes colonnes que Colab) dans un dossier temporaire."""

    def creer_dossier(self, predictions, metriques):
        dossier = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, dossier, ignore_errors=True)
        for nom, lignes in predictions.items():
            ecrire_csv(dossier / f"predictions_{nom}.csv", COLONNES_PREDICTIONS, lignes)
        for nom, lignes in metriques.items():
            ecrire_csv(dossier / f"metriques_{nom}.csv", COLONNES_METRIQUES, lignes)
        return dossier

    def dossier_standard(self):
        return self.creer_dossier(
            predictions={
                "cereale": [
                    ligne_prediction("ble_dur", "TN31", 1.2, 1.0, "favorable"),
                    ligne_prediction("ble_dur", "TN21", 2.0, 2.0, "intermediaire"),
                    ligne_prediction("ble_dur", "TN52", "", None),
                    ligne_prediction("ble_dur", "TN31", 1.1, 1.0, "intermediaire", campagne="2024-2025"),
                ],
                "lentille": [ligne_prediction("lentille", "", 0.9, None, "non_fiable", "national", version="nat_v1")],
            },
            metriques={
                "cereale": [["ble_dur", 0.4, 0.6, 0.5, 0.55, 0.5, "v_test", "2013-2020"]],
                "lentille": [["lentille", 0.2, 0.3, 0.1, "", 0.5, "nat_v1", "2020-2024"]],
            },
        )

    def importer(self, dossier, **options):
        sortie = StringIO()
        call_command("importer_predictions", dossier=dossier, stdout=sortie, **options)
        return sortie.getvalue()


class CalculsTests(SimpleTestCase):
    def test_fourchette_80_et_90(self):
        self.assertAlmostEqual(calculs.coefficient(0.80), 1.2816, places=4)
        basse, haute = calculs.fourchette(2.0, 0.5)
        self.assertAlmostEqual(basse, 2.0 - 1.2816 * 0.5, places=3)
        self.assertAlmostEqual(haute, 2.0 + 1.2816 * 0.5, places=3)
        basse90, haute90 = calculs.fourchette(2.0, 0.5, confiance=0.90)
        self.assertLess(basse90, basse)
        self.assertGreater(haute90, haute)
        self.assertEqual(calculs.fourchette(0.2, 0.5)[0], 0)  # jamais de rendement négatif
        with self.assertRaises(ValueError):
            calculs.coefficient(1.5)

    def test_risque(self):
        # Prévision exactement à 80 % de la moyenne : une chance sur deux d'être en dessous.
        self.assertAlmostEqual(calculs.proba_faible(0.8, 1.0, 0.3), 0.5)
        self.assertLess(calculs.proba_faible(2.0, 1.0, 0.3), 0.01)
        self.assertIsNone(calculs.proba_faible(1.0, None, 0.3))
        self.assertEqual(calculs.proba_faible(0.5, 1.0, 0), 1.0)  # sigma nul

    def test_classe_et_production(self):
        self.assertEqual(calculs.classe(1.11, 1.0), "favorable")
        self.assertEqual(calculs.classe(1.09, 1.0), "intermediaire")
        self.assertEqual(calculs.classe(0.89, 1.0), "faible")
        self.assertEqual(calculs.classe(1.0, None), "non_fiable")
        self.assertEqual(calculs.classe(1.25, 1.0, seuil_pct=30), "intermediaire")
        self.assertAlmostEqual(calculs.production(1.82, 12.5), 22.75)
        self.assertIsNone(calculs.production(None, 10))


@unittest.skipUnless(any(settings.MODELLING_DIR.glob("predictions_*.csv")), "data/modelling absent")
class CoherenceFichiersTests(DossierModellingMixin, APITestCase):
    """Les fonctions du backend redonnent les valeurs des fichiers de Colab, ligne par ligne."""

    def test_toutes_les_lignes(self):
        call_command("charger_referentiels", stdout=StringIO())
        self.importer(settings.MODELLING_DIR)
        sigma = dict(MetriqueModele.objects.values_list("culture_id", "ecart_type_erreur"))
        verifiees = 0
        for p in Prediction.objects.exclude(rendement_predit_t_ha=None).select_related("culture"):
            s, r, m = sigma[p.culture_id], p.rendement_predit_t_ha, p.moyenne_historique_t_ha
            ou = f"{p.culture.code} {p.gouvernorat_id} {p.campagne_id}"
            basse, haute = calculs.fourchette(r, s)
            self.assertAlmostEqual(basse, p.borne_basse_t_ha, delta=0.002, msg=ou)
            self.assertAlmostEqual(haute, p.borne_haute_t_ha, delta=0.002, msg=ou)
            self.assertEqual(calculs.classe(r, m), p.classe, msg=ou)
            if m is not None:
                self.assertAlmostEqual(calculs.proba_faible(r, m, s), p.proba_faible_rendement, delta=0.002, msg=ou)
                # Les fichiers arrondissent la prévision et la moyenne à 3 décimales (± 0,0005) : l'écart
                # recalculé peut donc différer un peu, surtout quand la moyenne est petite.
                tolerance = 0.06 + 100 * 0.0005 * (1 / m + r / m**2)
                self.assertAlmostEqual(calculs.ecart_moyenne(r, m), p.ecart_moyenne_pct, delta=tolerance, msg=ou)
            verifiees += 1
        self.assertGreater(verifiees, 400)


class ImportTests(DossierModellingMixin, APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())

    def test_import(self):
        sortie = self.importer(self.dossier_standard())
        self.assertEqual(Prediction.objects.count(), 5)
        self.assertEqual(MetriqueModele.objects.count(), 2)
        nationale = Prediction.objects.get(culture__code="lentille")
        self.assertIsNone(nationale.gouvernorat)
        self.assertIsNone(Prediction.objects.get(gouvernorat__pcode="TN52").rendement_predit_t_ha)
        # Culture inconnue : créée automatiquement et signalée.
        lentille = Culture.objects.get(code="lentille")
        self.assertEqual((lentille.nom, lentille.categorie.code, lentille.niveau), ("Lentille", "autres", "national"))
        self.assertIn("lentille", sortie)
        self.assertEqual(ImportPredictions.objects.get().nombre_predictions, 5)

    def test_niveaux_des_cultures(self):
        self.importer(self.dossier_standard())
        self.assertEqual(Culture.objects.get(code="ble_dur").niveau, "regional")
        # Une culture « prévue » au départ mais absente des fichiers passe en historique seulement.
        self.assertEqual(Culture.objects.get(code="tomate").niveau, "historique")

    def test_vide_puis_recharge(self):
        self.importer(self.dossier_standard())
        dossier = self.creer_dossier(
            predictions={"orge": [ligne_prediction("orge", "TN41", 1.0, 1.0)]},
            metriques={"orge": [["orge", 0.3, 0.4, 0.5, 0.4, 0.35, "orge_v2", "2015-2020"]]},
        )
        self.importer(dossier)
        self.assertEqual(list(Prediction.objects.values_list("culture__code", flat=True)), ["orge"])
        self.assertEqual(list(MetriqueModele.objects.values_list("version_modele", flat=True)), ["orge_v2"])

    def test_simulation(self):
        sortie = self.importer(self.dossier_standard(), simulation=True)
        self.assertIn("Simulation", sortie)
        self.assertEqual(Prediction.objects.count(), 0)

    def test_fichier_invalide_base_inchangee(self):
        self.importer(self.dossier_standard())
        cas = {
            "colonne manquante": None,
            "pcode inconnu": [ligne_prediction("orge", "TN99", 1.0, 1.0)],
            "classe inconnue": [ligne_prediction("orge", "TN41", 1.0, 1.0, "excellente")],
            "doublon": [ligne_prediction("orge", "TN41", 1.0, 1.0)] * 2,
            "rendement vide sans non_fiable": [["orge", "TN41", "2025-2026", "", "", "", "", "", "", "faible", "regional", "v"]],
        }
        for nom, lignes in cas.items():
            with self.subTest(nom):
                dossier = self.creer_dossier({"orge": lignes or []}, {})
                if lignes is None:
                    ecrire_csv(dossier / "predictions_orge.csv", COLONNES_PREDICTIONS[:-1], [])
                with self.assertRaises(CommandError):
                    self.importer(dossier)
                self.assertEqual(Prediction.objects.count(), 5)  # rien n'a changé


@patch("prediction.service.codes_actifs", new=lambda: ["ble_dur","lentille","agrumes"])
class ApiPredictionTests(DossierModellingMixin, APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.agriculteur = Utilisateur.objects.create_user("amine", "amine@example.com", "Champ!Violet_7294")
        cls.admin = Utilisateur.objects.create_user(
            "chef", "chef@example.com", "Champ!Violet_7294", role=Utilisateur.Role.ADMIN
        )

    def setUp(self):
        self.importer(self.dossier_standard())

    def test_estimations_passees_seulement_sans_chiffre_officiel(self):
        url = reverse("prediction:passees") + "?culture=ble_dur"
        self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED)  # réservé aux comptes
        self.client.force_authenticate(self.agriculteur)
        reponse = self.client.get(url)
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        # Seule la campagne passée 2024-2025 (récolte 2025) ; jamais la campagne prévue 2025-2026.
        self.assertEqual([v[:3] for v in reponse.data["valeurs"]], [["TN31", 2025, 1.1]])
        self.assertEqual(self.client.get(url + "&pcode=TN21").data["valeurs"], [])
        # Un chiffre officiel arrive pour cette année : il l'emporte, l'estimation disparaît.
        RendementHistorique.objects.create(
            culture=Culture.objects.get(code="ble_dur"), gouvernorat=Gouvernorat.objects.get(pcode="TN31"), annee=2025,
            campagne=SaisonAgricole.objects.get(libelle="2024-2025"), rendement_t_ha=1.4, source="crda_test",
        )
        self.assertEqual(self.client.get(url).data["valeurs"], [])
        self.assertEqual(self.client.get(reverse("prediction:passees")).status_code, status.HTTP_400_BAD_REQUEST)

    def test_catalogue_public_sans_valeurs(self):
        reponse = self.client.get(reverse("prediction:catalogue"))
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        ble = next(c for c in reponse.data if c["code"] == "ble_dur")
        self.assertEqual(ble["prevision"]["campagne"], "2025-2026")
        self.assertEqual(ble["prevision"]["nombre_gouvernorats"], 2)  # TN52 non fiable
        self.assertNotIn("rendement_predit_t_ha", str(reponse.data))
        self.assertTrue(next(c for c in reponse.data if c["code"] == "lentille")["prevision"]["nationale"])

    def test_carte_reservee_aux_comptes(self):
        url = reverse("prediction:carte") + "?culture=ble_dur"
        self.assertEqual(self.client.get(url).status_code, status.HTTP_401_UNAUTHORIZED)
        self.client.force_authenticate(self.agriculteur)
        reponse = self.client.get(url)
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        # Seulement la campagne à venir, jamais 2024-2025.
        self.assertEqual(reponse.data["campagne"], "2025-2026")
        self.assertEqual([g["pcode"] for g in reponse.data["gouvernorats"]], ["TN21", "TN31", "TN52"])
        self.assertIsNone(reponse.data["nationale"])
        self.assertEqual(reponse.data["metrique"]["sigma"], 0.5)

    def test_confiance_recalcule_la_fourchette(self):
        self.client.force_authenticate(self.agriculteur)
        url = reverse("prediction:carte") + "?culture=ble_dur"
        tn31 = lambda r: next(g for g in r.data["gouvernorats"] if g["pcode"] == "TN31")  # noqa: E731
        a80, a90 = tn31(self.client.get(url)), tn31(self.client.get(url + "&confiance=0.9"))
        self.assertAlmostEqual(a90["borne_haute_t_ha"], 1.2 + calculs.coefficient(0.9) * 0.5, places=3)
        self.assertGreater(a90["borne_haute_t_ha"], a80["borne_haute_t_ha"])
        self.assertEqual(self.client.get(url + "&confiance=2").status_code, status.HTTP_400_BAD_REQUEST)

    def test_valeur_nationale(self):
        self.client.force_authenticate(self.agriculteur)
        reponse = self.client.get(reverse("prediction:carte") + "?culture=lentille")
        self.assertEqual(reponse.data["gouvernorats"], [])
        self.assertEqual(reponse.data["nationale"]["rendement_predit_t_ha"], 0.9)

    def test_fiche_gouvernorat(self):
        self.client.force_authenticate(self.agriculteur)
        reponse = self.client.get(reverse("prediction:gouvernorat", args=["TN31"]))
        self.assertEqual([p["culture"]["code"] for p in reponse.data["predictions"]], ["ble_dur", "lentille"])
        self.assertEqual(self.client.get(reverse("prediction:gouvernorat", args=["TN99"])).status_code, 404)

    def test_metriques_administrateur(self):
        url = reverse("prediction:metriques")
        self.client.force_authenticate(self.agriculteur)
        self.assertEqual(self.client.get(url).status_code, status.HTTP_403_FORBIDDEN)
        self.client.force_authenticate(self.admin)
        reponse = self.client.get(url)
        # Des scores sans fichiers exécutables ne sont pas des déploiements.
        with tempfile.TemporaryDirectory() as vide, override_settings(MODELLING_DIR=Path(vide)):
            self.assertEqual(self.client.get(url).data["metriques"], [])
        self.assertEqual(reponse.data["dernier_import"]["nombre_predictions"], 5)

    def test_prediction_des_exploitations(self):
        Exploitation.objects.create(
            proprietaire=self.agriculteur, nom="Ferme 1", superficie_ha=10,
            gouvernorat=Gouvernorat.objects.get(pcode="TN31"), culture=Culture.objects.get(code="ble_dur"),
        )
        Exploitation.objects.create(
            proprietaire=self.agriculteur, nom="Ferme 2", superficie_ha=5,
            gouvernorat=Gouvernorat.objects.get(pcode="TN52"), culture=Culture.objects.get(code="ble_dur"),
        )
        Exploitation.objects.create(
            proprietaire=self.agriculteur, nom="Ferme 3", superficie_ha=5,
            gouvernorat=Gouvernorat.objects.get(pcode="TN52"), culture=Culture.objects.get(code="agrumes"),
        )
        self.client.force_authenticate(self.agriculteur)
        reponse = self.client.get(reverse("exploitations:liste"))
        par_nom = {e["nom"]: e["prediction"] for e in reponse.data}
        self.assertEqual(par_nom["Ferme 1"]["production_t"], 12.0)  # 1,2 t/ha × 10 ha
        self.assertEqual(par_nom["Ferme 1"]["classe"], "favorable")
        self.assertIn("fiable", par_nom["Ferme 2"]["motif"])
        self.assertIn("historique", par_nom["Ferme 3"]["motif"])

# --- Service de prédiction (formulaire agriculteur) ------------------------------------------------------


class FauxModele:
    """Modèle factice au format scikit-learn : rendement = moyenne × (1 + part irriguée) + pluie / 1000."""

    feature_names_in_ = ["culture", "pluie_campagne", "nb_mois_secs", "temp_moy_printemps", "part_irriguee",
                         "moyenne_historique", "annee"]

    def predict(self, x):
        l = x.iloc[0]
        part = 0.0 if math.isnan(l["part_irriguee"]) else l["part_irriguee"]
        return [l["moyenne_historique"] * (1 + part) + l["pluie_campagne"] / 1000]


class FauxModeleRegistre:
    def predict(self, x):
        l = x.iloc[0]
        return [l["rendement_n_1_t_ha"] + l["densite_arbres_ha"] / 100]


MOIS_CLIMAT = (
    [f"pluie_mm_prec_{m:02d}" for m in (9, 10, 11, 12)] + [f"pluie_mm_{m:02d}" for m in range(1, 6)]
    + [f"temp_moy_c_{m:02d}" for m in (3, 4, 5)] + ["temp_max_c_04", "temp_max_c_05"]
    + [f"humidite_sol_racinaire_{m:02d}" for m in range(1, 5)]
)


class DossierModelesMixin(DossierModellingMixin):
    def dossier_modeles(self):
        dossier = self.dossier_standard()
        (dossier / "data").mkdir()
        (dossier / "modele").mkdir()
        ecrire_csv(dossier / "data" / "variables_test.csv", ["culture", "pcode", "part_irriguee", "moyenne_historique"], [
            ["ble_dur", "TN31", "0.25", "1.0"],
            ["ble_dur", "TN52", "", ""],  # non fiable : pas de moyenne
        ])
        # 2026 : pluie 10 mm chaque mois de sept. à mai (9 mois), températures pas encore publiées.
        pluie_2026 = ["10"] * 9 + [""] * 9
        normale = ["50"] * 9 + ["15"] * 9
        ecrire_csv(dossier / "data" / "climat_mensuel.csv", ["pcode", "annee", *MOIS_CLIMAT], [
            ["TN31", "2026", *pluie_2026], ["TN31", "2000", *normale],
        ])
        joblib.dump(FauxModele(), dossier / "modele" / "modele_v_test.joblib")

        beja = Gouvernorat.objects.get(pcode="TN21")
        contexte = lambda regime, densite, surface: {  # noqa: E731
            "gouvernorat": "BEJA", "saison": "annuelle", "regime": regime, "superficie_ref_ha": surface,
            "nb_annees_recalees": 2, "derniere_annee_officielle": 2023, "derniere_annee_serie": 2025,
            "variables_2026": {"gouvernorat": beja.nom, "regime": regime, "rendement_n_1_t_ha": 2.0,
                               "densite_arbres_ha": densite},
        }
        registre = {"olive_huile": {
            "fichier_modele": "modele/modele_olive_test.joblib",
            "variables": ["gouvernorat", "regime", "rendement_n_1_t_ha", "densite_arbres_ha"],
            "schema_utilisateur": {
                "champs": ["surface_ha", "nombre_arbres", "regime"],
                "options_regime": ["irrigue", "pluvial", "tous_regimes"],
                "densite_defaut_ha": {"irrigue": 200.0, "pluvial": 60.0, "tous_regimes": 90.0},
                "taux_huile_pct": 20.0,
            },
            "contextes": {"Béja|annuelle|irrigue": contexte("irrigue", 200.0, 50),
                          "Béja|annuelle|pluvial": contexte("pluvial", 60.0, 500)},
        }}
        (dossier / "modele" / "registre_test.json").write_text(json.dumps(registre), encoding="utf-8")
        joblib.dump(FauxModeleRegistre(), dossier / "modele" / "modele_olive_test.joblib")
        return dossier


class ServicePredictionTests(DossierModelesMixin, APITestCase):
    def test_verification_groupee_et_isolement_zone_invalide(self):
        modele = Mock(spec=service.ModeleSaisonnier)
        modele.empreinte = "test"
        entrees = {p: Mock(valeurs={"pcode": p}) for p in ("TN11", "TN12")}
        with patch("prediction.service.charger_modele") as charger:
            lot = charger.return_value
            lot.feature_names_in_ = ["pcode"]
            lot.predict.return_value = [2, 3]
            self.assertEqual(service._tester_entrees(modele, "test", "fichier", entrees), ["TN11", "TN12"])
            lot.predict.assert_called_once()
            modele.predire.assert_not_called()
            lot.predict.return_value = [math.nan, 3]
            modele.predire.side_effect = [service.Indisponible("prévision invalide"), 3]
            self.assertEqual(service._tester_entrees(modele, "test", "fichier", entrees), ["TN12"])

    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.agriculteur = Utilisateur.objects.create_user("amine", "amine@example.com", "Champ!Violet_7294")

    def setUp(self):
        dossier = self.dossier_modeles()
        self.importer(dossier)
        reglage = override_settings(MODELLING_DIR=dossier)
        reglage.enable()
        self.addCleanup(reglage.disable)
        self.client.force_authenticate(self.agriculteur)

    def estimer(self, **corps):
        return self.client.post(reverse("prediction:estimation"), corps, format="json")

    def formulaire(self, culture, pcode):
        return self.client.get(reverse("prediction:formulaire") + f"?culture={culture}&gouvernorat={pcode}")

    def test_compte_obligatoire(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get(reverse("prediction:estimation")).status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(self.estimer(culture="ble_dur", gouvernorat="TN31").status_code, status.HTTP_401_UNAUTHORIZED)

    def test_modeles_decouverts_sans_code_par_culture(self):
        reponse = self.client.get(reverse("prediction:estimation"))
        par_culture = {c["culture"]: c["gouvernorats"] for c in reponse.data["cultures"]}
        self.assertEqual(par_culture, {"ble_dur": ["TN31"], "olive_huile": ["TN21"]})

    def test_empreinte_du_fichier_de_la_version_importee(self):
        dossier = Path(settings.MODELLING_DIR)
        fichier = dossier / "modele" / "modele_v_test.joblib"
        manifeste = dossier / "modele" / "integrite.json"
        modele = service.modele_pour("ble_dur")
        self.assertEqual((modele.chemin_modele(), modele.empreinte), (fichier, None))  # pas de manifeste

        empreinte = hashlib.sha256(fichier.read_bytes()).hexdigest()
        manifeste.write_text(json.dumps({"modele_v_test.joblib": empreinte, "modele_v_ancien.joblib": "0"}),
                             encoding="utf-8")
        modele = service.modele_pour("ble_dur")
        self.assertEqual((modele.chemin_modele(), modele.empreinte), (fichier, empreinte))
        self.assertIsNotNone(modele.modele())

        manifeste.write_text(json.dumps({"modele_v_test.joblib": "0" * 64}), encoding="utf-8")
        with self.assertRaises(service.Indisponible):  # fichier modifié depuis l'export : jamais chargé
            service.modele_pour("ble_dur").modele()

    def test_formules_du_climat(self):
        ligne = {f"pluie_mm_prec_{m:02d}": 30.0 for m in (9, 10, 11, 12)}
        ligne |= {f"pluie_mm_{m:02d}": 10.0 for m in (1, 2, 3, 4, 5)}
        ligne |= {"temp_max_c_04": 25.0, "temp_max_c_05": None}
        self.assertEqual(CLIMAT["pluie_automne"](ligne), 90)
        self.assertEqual(CLIMAT["pluie_hiver"](ligne), 50)
        self.assertEqual(CLIMAT["pluie_campagne"](ligne), 120 + 50)
        self.assertEqual(CLIMAT["nb_mois_secs"](ligne), 4)  # janv. à avril < 20 mm ; nov. et déc. non
        self.assertEqual(CLIMAT["temp_max_printemps"](ligne), 25)
        self.assertTrue(math.isnan(CLIMAT["temp_moy_printemps"](ligne)))  # manquant → NaN (médiane du modèle)

    def test_formulaire_question_irrigation(self):
        reponse = self.formulaire("ble_dur", "TN31")
        self.assertTrue(reponse.data["disponible"])
        self.assertEqual(reponse.data["campagne"], "2025-2026")
        self.assertEqual([c["nom"] for c in reponse.data["champs"]], ["irrigue"])
        self.assertIn("25 %", reponse.data["champs"][0]["aide"])

    def test_gouvernorat_non_fiable_sans_modele(self):
        reponse = self.formulaire("ble_dur", "TN52")
        self.assertFalse(reponse.data["disponible"])
        self.assertIn("non disponible pour ce gouvernorat", reponse.data["motif"])
        self.assertFalse(self.estimer(culture="ble_dur", gouvernorat="TN52").data["disponible"])

    def test_estimation_cereale(self):
        # Sans réponse : part irriguée du gouvernorat (0,25) ; pluie de la campagne = 9 × 10 mm.
        r = self.estimer(culture="ble_dur", gouvernorat="TN31", superficie_ha="10").data
        self.assertAlmostEqual(r["rendement_predit_t_ha"], 1.0 * 1.25 + 0.09, places=3)
        self.assertAlmostEqual(r["production_t"], 13.4, places=1)
        self.assertEqual(r["classe"], "favorable")  # +34 % vs moyenne 1,0
        self.assertAlmostEqual(r["borne_haute_t_ha"], 1.34 + calculs.coefficient() * 0.5, places=3)
        pluie = next(e for e in r["entrees"] if e["nom"] == "pluie_campagne")
        self.assertEqual((pluie["valeur"], pluie["normale"]), (90, 450))
        self.assertTrue(any("température moyenne de printemps" in h for h in r["hypotheses"]))
        # Oui → part irriguée 1 ; Non → 0.
        oui = self.estimer(culture="ble_dur", gouvernorat="TN31", reponses={"irrigue": "oui"}).data
        non = self.estimer(culture="ble_dur", gouvernorat="TN31", reponses={"irrigue": "non"}).data
        self.assertAlmostEqual(oui["rendement_predit_t_ha"], 2.09, places=3)
        self.assertAlmostEqual(non["rendement_predit_t_ha"], 1.09, places=3)
        self.assertEqual(self.estimer(culture="ble_dur", gouvernorat="TN31", reponses={"irrigue": "peut-être"}).status_code, 400)

    def test_registre_regime_et_arbres(self):
        champs = self.formulaire("olive_huile", "TN21").data["champs"]
        self.assertEqual([c["nom"] for c in champs], ["regime", "nombre_arbres"])  # une seule saison : pas de question
        regime = champs[0]
        self.assertEqual([o["libelle"] for o in regime["options"]], ["Irrigué", "Pluvial (en sec)", "Irrigué et pluvial"])
        self.assertEqual(regime["defaut"], "pluvial")  # le cas le plus étendu
        # Densité habituelle du cas pluvial : 2,0 + 60 / 100.
        r = self.estimer(culture="olive_huile", gouvernorat="TN21").data
        self.assertAlmostEqual(r["rendement_predit_t_ha"], 2.6, places=3)
        self.assertTrue(any("estimés" in h for h in r["hypotheses"]))
        # 1 000 arbres sur 5 ha → 200 arbres/ha.
        r = self.estimer(culture="olive_huile", gouvernorat="TN21", superficie_ha="5",
                         reponses={"regime": "irrigue", "nombre_arbres": "1000"}).data
        self.assertAlmostEqual(r["rendement_predit_t_ha"], 4.0, places=3)
        self.assertEqual(r["contexte"], "Irrigué")
        self.assertFalse(any("extrapolation" in h for h in r["hypotheses"]))  # cas observé
        erreur = self.estimer(culture="olive_huile", gouvernorat="TN21", reponses={"nombre_arbres": "1000"})
        self.assertIn("nombre_arbres", erreur.data)  # pas de superficie pour calculer la densité
        self.assertIn("regime", self.estimer(culture="olive_huile", gouvernorat="TN21", reponses={"regime": "x"}).data)

    def test_regime_non_suivi_extrapole(self):
        # « Irrigué et pluvial » n'est pas suivi à Béja : parti du cas le plus étendu (pluvial), régime changé,
        # densité habituelle du régime choisi (90 arbres/ha) → 2,0 + 0,9.
        r = self.estimer(culture="olive_huile", gouvernorat="TN21", reponses={"regime": "tous_regimes"}).data
        self.assertAlmostEqual(r["rendement_predit_t_ha"], 2.9, places=3)
        self.assertTrue(any("extrapolation" in h for h in r["hypotheses"]))

    def test_equivalent_huile(self):
        # 1 000 arbres sur 5 ha → 4,0 t/ha d'olives → 20 t ; huile à 20 % : 4 t, soit 4 000 kg / 0,916 ≈ 4 367 L.
        r = self.estimer(culture="olive_huile", gouvernorat="TN21", superficie_ha="5",
                         reponses={"regime": "irrigue", "nombre_arbres": "1000"}).data
        self.assertEqual(r["huile"]["taux_pct"], 20.0)
        self.assertAlmostEqual(r["huile"]["t_ha"], 0.8, places=3)
        self.assertAlmostEqual(r["huile"]["tonnes"], 4.0, places=3)
        self.assertEqual(r["huile"]["litres"], 4367)
        self.assertIsNone(self.estimer(culture="ble_dur", gouvernorat="TN31").data["huile"])  # culture non concernée

    def test_production_egale_rendement_affiche_fois_surface(self):
        # 6 arbres sur 5 ha → 1,2 arbre/ha → rendement 2,012 t/ha, affiché 2,01 : production 2,01 × 5 = 10,05 t
        # (avant : 10,06 arrondi à 10,1 ; et l'écran montrait « 10 t »).
        r = self.estimer(culture="olive_huile", gouvernorat="TN21", superficie_ha="5",
                         reponses={"regime": "irrigue", "nombre_arbres": "6"}).data
        self.assertAlmostEqual(r["rendement_predit_t_ha"], 2.012, places=3)
        self.assertEqual(r["production_t"], 10.05)
        self.assertIsNone(r["production_haute_t"])  # pas de métriques (sigma) pour cette culture : pas de fourchette

    def test_culture_sans_modele(self):
        reponse = self.formulaire("agrumes", "TN31")
        self.assertEqual(reponse.status_code, 400)
        self.assertEqual(self.estimer(culture="inconnue", gouvernorat="TN31").status_code, 400)


def _vrais_modeles_utilisables():
    try:
        import sklearn
    except ImportError:
        return False
    return sklearn.__version__ == "1.6.1" and any(settings.MODELLING_DIR.glob("modele/*.joblib"))


@unittest.skipUnless(_vrais_modeles_utilisables(), "modèles .joblib absents ou scikit-learn ≠ 1.6.1")
class CoherenceModelesTests(DossierModellingMixin, APITestCase):
    """Le service, avec les vrais modèles, redonne les prévisions des fichiers de Colab."""

    def setUp(self):
        call_command("charger_referentiels", stdout=StringIO())
        self.importer(settings.MODELLING_DIR)

    def test_service_redonne_les_fichiers(self):
        campagne = service.campagne_prevision()
        ecarts = []
        indices = 0
        disponibles = {c["culture"]: c["gouvernorats"] for c in service.interrogeables()}
        for m in service.modeles():
            for code in m.cultures() & disponibles.keys():
                culture = Culture.objects.get(code=code)
                for pcode in m.gouvernorats(code):
                    carte = Prediction.objects.filter(culture=culture, gouvernorat__pcode=pcode, campagne__libelle=campagne).first()
                    if isinstance(m, service.ModeleSaisonnier):
                        self.assertIsNotNone(carte)
                        g = Gouvernorat.objects.get(pcode=pcode)
                        entree = m.entree(code, g, {}, None, service.annee_de_recolte(campagne))
                        self.assertTrue(math.isfinite(m.predire(code, entree)))
                        r = service.estimer(culture, g, superficie=2)
                        self.assertEqual(r["version_modele"], m.version)
                        ligne = m.lignes[code, pcode]
                        if m.indice:
                            self.assertIsNone(carte.rendement_predit_t_ha)
                            self.assertIsNone(r["production_t"])
                            self.assertEqual(r["ecart_carte_pct"], float(ligne["ecart_moyenne_pct"]))
                            indices += 1
                        else:
                            self.assertEqual(carte.rendement_predit_t_ha, float(ligne["rendement_predit_t_ha"]))
                            ecarts.append((abs(r["rendement_predit_t_ha"] - carte.rendement_predit_t_ha), code, pcode))
                        continue
                    if carte is None or carte.rendement_predit_t_ha is None:
                        continue
                    g = Gouvernorat.objects.get(pcode=pcode)
                    if hasattr(m, "_contextes"):  # registre : moyenne des cas pondérée par la superficie
                        cas = [(service.estimer(culture, g, {"saison": x.get("saison"), "regime": x.get("regime")})
                                ["rendement_predit_t_ha"], x.get("superficie_ref_ha") or 0)
                               for _, x in m._contextes(code, pcode)]
                        valeur = sum(v * w for v, w in cas) / sum(w for _, w in cas)
                    else:
                        part = m.lignes[(code, pcode)].get("part_irriguee")
                        if part is None or math.isnan(part):
                            continue  # part irriguée manquante : le fichier de Colab a utilisé une autre valeur
                        valeur = service.estimer(culture, g)["rendement_predit_t_ha"]
                    ecarts.append((abs(valeur - carte.rendement_predit_t_ha), code, pcode))
        self.assertGreater(len(ecarts), 0)
        self.assertGreaterEqual(len(ecarts) + indices, sum(len(g) for g in disponibles.values()) - 3)
        self.assertLess(max(ecarts)[0], 0.01, max(ecarts))


# --- Culture de niveau « historique » (pas de modèle retenu) ---------------------------------------------


class CultureHistoriqueTests(DossierModelesMixin, APITestCase):
    """
    Une culture sans modèle retenu (ici le pommier) : son historique s'affiche, jamais une prévision, et aucune
    route ne plante sans prévision ni métrique. Ses anciens fichiers rangés dans un sous-dossier sont ignorés.
    """

    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        cls.agriculteur = Utilisateur.objects.create_user("amine", "amine@example.com", "Champ!Violet_7294")
        cls.admin = Utilisateur.objects.create_user(
            "chef", "chef@example.com", "Champ!Violet_7294", role=Utilisateur.Role.ADMIN
        )
        cls.pomme = Culture.objects.get(code="pomme")
        cls.kasserine = Gouvernorat.objects.get(pcode="TN42")
        RendementHistorique.objects.create(
            culture=cls.pomme, gouvernorat=cls.kasserine, annee=2020, rendement_t_ha=12.5,
            campagne=SaisonAgricole.objects.get(libelle="2019-2020"),
        )

    def setUp(self):
        dossier = self.dossier_modeles()
        # Anciens fichiers du pommier archivés : ni l'import ni le service ne doivent les lire.
        archives = dossier / "_archives_ayoub"
        (archives / "modele").mkdir(parents=True)
        ecrire_csv(archives / "predictions_pomme.csv", COLONNES_PREDICTIONS,
                   [ligne_prediction("pomme", "TN42", 14.0, 12.0, "favorable", "regional_indicatif")])
        ecrire_csv(archives / "metriques_pomme.csv", COLONNES_METRIQUES,
                   [["pomme", 1.0, 1.2, 0.1, 0.9, 1.1, "pomme_ayoub_v2", "2022-2024"]])
        joblib.dump(FauxModeleRegistre(), archives / "modele" / "modele_pomme_ayoub.joblib")
        self.importer(dossier)
        reglage = override_settings(MODELLING_DIR=dossier)
        reglage.enable()
        self.addCleanup(reglage.disable)

    def test_archives_ignorees_et_niveau_historique(self):
        self.pomme.refresh_from_db()
        self.assertEqual(self.pomme.niveau, Culture.Niveau.HISTORIQUE)
        self.assertFalse(Prediction.objects.filter(culture=self.pomme).exists())
        self.assertFalse(MetriqueModele.objects.filter(culture=self.pomme).exists())

    def test_catalogue(self):
        for url in ["prediction:catalogue", "referentiels:cultures"]:
            self.assertNotIn("pomme", [c["code"] for c in self.client.get(reverse(url)).data])
        self.assertTrue(RendementHistorique.objects.filter(culture=self.pomme).exists())

    def test_carte_et_historique(self):
        self.client.force_authenticate(self.agriculteur)
        carte = self.client.get(reverse("prediction:carte") + "?culture=pomme")
        self.assertEqual(carte.status_code, status.HTTP_400_BAD_REQUEST)
        fiche = self.client.get(reverse("prediction:gouvernorat", args=["TN42"]))
        self.assertNotIn("pomme", [p["culture"]["code"] for p in fiche.data["predictions"]])
        # Données conservées mais inaccessibles en l'absence d'un modèle publié.
        serie = self.client.get(reverse("donnees:historique_gouvernorat", args=["TN42"]) + "?culture=pomme")
        self.assertEqual(serie.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(RendementHistorique.objects.get(culture=self.pomme).rendement_t_ha, 12.5)

    def test_formulaire_et_estimation(self):
        self.client.force_authenticate(self.agriculteur)
        possibles = self.client.get(reverse("prediction:estimation")).data["cultures"]
        self.assertNotIn("pomme", [c["culture"] for c in possibles])
        formulaire = self.client.get(reverse("prediction:formulaire") + "?culture=pomme&gouvernorat=TN42")
        self.assertEqual(formulaire.status_code, status.HTTP_400_BAD_REQUEST)
        estimation = self.client.post(reverse("prediction:estimation"), {"culture": "pomme", "gouvernorat": "TN42"}, format="json")
        self.assertEqual(estimation.status_code, status.HTTP_400_BAD_REQUEST)

    def test_exploitation_et_metriques(self):
        Exploitation.objects.create(
            proprietaire=self.agriculteur, nom="Verger", superficie_ha=3, gouvernorat=self.kasserine, culture=self.pomme,
        )
        self.client.force_authenticate(self.agriculteur)
        self.assertEqual(self.client.get(reverse("exploitations:liste")).data, [])
        self.assertTrue(Exploitation.objects.filter(nom="Verger").exists())
        self.assertEqual(self.client.get(reverse("exploitations:tableau_de_bord")).status_code, status.HTTP_200_OK)
        self.client.force_authenticate(self.admin)
        metriques = self.client.get(reverse("prediction:metriques"))
        self.assertEqual(metriques.status_code, status.HTTP_200_OK)
        self.assertNotIn("pomme", [m["culture"] for m in metriques.data["metriques"]])
