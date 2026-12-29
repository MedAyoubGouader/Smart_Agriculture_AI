"""Tests de l'app donnees : import de l'historique officiel (règles d'agrégation, alertes) et API publique."""

import csv
import shutil
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import call_command
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase
from unittest.mock import patch

from referentiels.models import Culture, Gouvernorat, SaisonAgricole

from .management.commands.preparer_historique_crda import chiffree, minimum_recent
from .models import RendementHistorique

COLONNES = ["culture", "famille", "gouvernorat", "pcode", "delegation", "niveau", "annee", "saison", "regime",
            "variete", "superficie_ha", "production_t", "rendement_t_ha", "nombre_arbres", "densite_arbres_ha",
            "source", "alerte"]


def ligne(culture, pcode, annee, superficie, production, niveau="gouvernorat", saison="saison",
          regime="tous_regimes", delegation="", alerte="", famille="maraichage"):
    return [culture, famille, "", pcode, delegation, niveau, annee, saison, regime, "standard", superficie, production,
            production / superficie, "", "", "test", alerte]


class ImportHistoriqueTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())

    def setUp(self):
        self.dossier = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dossier, ignore_errors=True)
        (self.dossier / "data").mkdir()

    def ecrire(self, nom, colonnes, lignes):
        with (self.dossier / "data" / nom).open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(colonnes)
            ecrivain.writerows(lignes)

    def importer(self):
        sortie = StringIO()
        call_command("importer_historique", dossier=self.dossier, stdout=sortie)
        return sortie.getvalue()

    def valeur(self, culture, pcode, annee):
        return RendementHistorique.objects.get(culture__code=culture, gouvernorat__pcode=pcode, annee=annee)

    def test_regles_d_agregation(self):
        self.ecrire("historique_tomate.csv", COLONNES, [
            # 2010 : « tous_regimes » prioritaire sur le détail irrigué, + une autre saison additionnée.
            ligne("tomate", "TN31", 2010, 100, 5000),
            ligne("tomate", "TN31", 2010, 60, 3600, regime="irrigue"),
            ligne("tomate", "TN31", 2010, 50, 1500, saison="arriere_saison"),
            # 2011 : pas de « tous_regimes » → somme des régimes.
            ligne("tomate", "TN31", 2011, 30, 900, regime="irrigue"),
            ligne("tomate", "TN31", 2011, 70, 1400, regime="pluvial"),
            # 2012 : niveau gouvernorat prioritaire sur les délégations.
            ligne("tomate", "TN31", 2012, 100, 4000),
            ligne("tomate", "TN31", 2012, 10, 900, niveau="delegation", delegation="Sousse Ville"),
            # 2013 : seulement des délégations → somme.
            ligne("tomate", "TN31", 2013, 10, 300, niveau="delegation", delegation="A"),
            ligne("tomate", "TN31", 2013, 30, 1500, niveau="delegation", delegation="B"),
            # 2014 : ligne en alerte → ignorée.
            ligne("tomate", "TN31", 2014, 10, 9000, alerte="rendement_trop_eleve"),
        ])
        self.importer()
        self.assertAlmostEqual(self.valeur("tomate", "TN31", 2010).rendement_t_ha, 6500 / 150, places=3)
        self.assertAlmostEqual(self.valeur("tomate", "TN31", 2011).rendement_t_ha, 23.0)
        self.assertEqual(self.valeur("tomate", "TN31", 2012).superficie_ha, 100)
        self.assertEqual(self.valeur("tomate", "TN31", 2013).production_t, 1800)
        self.assertFalse(RendementHistorique.objects.filter(annee=2014).exists())
        self.assertEqual(self.valeur("tomate", "TN31", 2010).campagne.libelle, "2009-2010")

    def test_decouverte_des_fichiers_et_culture_nouvelle(self):
        self.ecrire("cereales_propre.csv", ["culture", "pcode", "gouvernorat", "annee", "production_t",
                                            "superficie_ha", "rendement_t_ha"], [["orge", "TN41", "Kairouan", 2020, 300, 200, 1.5]])
        self.ecrire("climat_mensuel.csv", ["pcode", "annee", "pluie_mm_01"], [["TN41", 2020, 12]])  # ignoré
        self.ecrire("historique_figue_de_barbarie.csv", COLONNES, [
            ligne("figue_de_barbarie", "TN41", 2020, 10, 50, famille="arboriculture")])
        sortie = self.importer()
        self.assertEqual(RendementHistorique.objects.count(), 2)
        self.assertIn("figue_de_barbarie", sortie)
        self.assertEqual(self.valeur("figue_de_barbarie", "TN41", 2020).culture.categorie.code, "arboriculture_fruitiere")

    def test_complements_de_data_processed(self):
        """Un 2e dossier complète le 1er sans jamais additionner deux sources du même chiffre."""
        complements = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, complements, ignore_errors=True)
        self.ecrire("historique_orge.csv", COLONNES, [
            ligne("orge", "TN16", 2020, 100, 150, famille="cereales"),
            ligne("orge", "TN17", 2017, 100, 0, famille="cereales", alerte="rendement_nul"),
        ])
        with (complements / "historique_cereales_crda.csv").open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(COLONNES)
            ecrivain.writerows([
                ligne("orge", "TN16", 2020, 999, 999, famille="cereales"),  # déjà dans le 1er dossier : ignorée
                ligne("orge", "TN16", 2021, 200, 400, famille="cereales"),
                ligne("orge", "TN17", 2017, 50, 90, famille="cereales"),  # comble une valeur en alerte
                ligne("orge", "TN42", 2024, 10, 9, famille="cereales", alerte="superficie_hors_plage"),
            ])
        call_command("importer_historique", dossier=[self.dossier, complements], stdout=StringIO())
        self.assertEqual(self.valeur("orge", "TN16", 2020).superficie_ha, 100)
        self.assertAlmostEqual(self.valeur("orge", "TN16", 2021).rendement_t_ha, 2.0)
        self.assertAlmostEqual(self.valeur("orge", "TN17", 2017).rendement_t_ha, 1.8)
        self.assertFalse(RendementHistorique.objects.filter(gouvernorat__pcode="TN42").exists())

    def test_controles_de_la_preparation_crda(self):
        officiel = {("orge", "TN42", 2000 + i): 60000.0 + 1000 * i for i in range(21)}
        # Les 20 dernières années seulement : 2001 → 2020, minimum 61 000 ha.
        self.assertEqual(minimum_recent(officiel, "orge", "TN42"), 61000)
        self.assertIsNone(minimum_recent(officiel, "orge", "TN43"))
        self.assertTrue(chiffree({"superficie_ha": 10.0, "production_t": 0.0}))
        self.assertFalse(chiffree({"superficie_ha": 10.0, "production_t": "  *  "}))
        self.assertFalse(chiffree({"superficie_ha": float("nan"), "production_t": 1.0}))

    def test_export_un_fichier_par_culture_reimportable(self):
        self.ecrire("historique_tomate.csv", COLONNES, [
            ligne("tomate", "TN31", 2010, 100, 5000),
            ligne("tomate", "TN31", 2010, 60, 3600, regime="irrigue"),  # détail ignoré : tous_regimes existe
            ligne("tomate", "TN12", 2011, 30, 900, regime="irrigue"),
            ligne("tomate", "TN12", 2011, 70, 1400, regime="pluvial"),
        ])
        self.ecrire("historique_ail.csv", COLONNES, [ligne("ail", "TN31", 2012, 10, 80)])
        self.importer()
        export = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, export, ignore_errors=True)
        (export / "historique_ancienne.csv").write_text("x\n", encoding="utf-8")  # fichier périmé : supprimé
        call_command("exporter_historique", dossier=export, stdout=StringIO())
        self.assertEqual(sorted(f.name for f in export.iterdir()),
                         ["LISEZ_MOI.md", "historique_ail.csv", "historique_tomate.csv"])
        with (export / "historique_tomate.csv").open(encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.DictReader(f))
        self.assertEqual([(l["pcode"], l["campagne"], l["superficie_ha"]) for l in lignes],
                         [("TN12", "2010-2011", "100.0"), ("TN31", "2009-2010", "100.0")])
        self.assertIn("`historique_tomate.csv`", (export / "LISEZ_MOI.md").read_text(encoding="utf-8"))
        # Réimporter les fichiers exportés redonne la même base.
        avant = sorted(RendementHistorique.objects.values_list("culture__code", "gouvernorat__pcode", "annee", "rendement_t_ha"))
        call_command("importer_historique", dossier=export, stdout=StringIO())
        apres = sorted(RendementHistorique.objects.values_list("culture__code", "gouvernorat__pcode", "annee", "rendement_t_ha"))
        self.assertEqual(avant, apres)

    def test_export_climat_un_fichier_par_gouvernorat(self):
        source = self.dossier / "climat_mensuel.csv"
        with source.open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(["pcode", "annee", "pluie_mm_01", "pluie_mm_12", "temp_moy_c_01", "pluie_mm_prec_12",
                               "inconnue_01"])
            ecrivain.writerow(["TN21", 1982, 80.5, 95, 10.2, 70, 1])  # prec_12 → décembre 1981
            ecrivain.writerow(["TN21", 1983, 60, "", "", 99, 1])  # décembre 1982 déjà connu : prec ignoré
        export = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, export, ignore_errors=True)
        call_command("exporter_climat", source=source, dossier=export, stdout=StringIO())
        self.assertEqual(sorted(f.name for f in export.iterdir()), ["LISEZ_MOI.md", "climat_TN21_beja.csv"])
        with (export / "climat_TN21_beja.csv").open(encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.DictReader(f))
        self.assertEqual([(l["annee"], l["mois"], l["campagne"], l["pluie_mm"]) for l in lignes], [
            ("1981", "12", "1981-1982", "70.0"), ("1982", "1", "1981-1982", "80.5"),
            ("1982", "12", "1982-1983", "95.0"), ("1983", "1", "1982-1983", "60.0"),
        ])
        self.assertEqual(lignes[1]["temp_moy_c"], "10.2")
        self.assertEqual(lignes[3]["temp_moy_c"], "")

    def test_dataset_cereales_rendement_climat_et_irrigation(self):
        for annee, rendement in ((1981, 1.0), (1982, 1.5), (2022, 1.17)):
            RendementHistorique.objects.create(
                culture=Culture.objects.get(code="ble_dur"), gouvernorat=Gouvernorat.objects.get(pcode="TN21"),
                annee=annee, campagne=SaisonAgricole.objects.get(libelle=f"{annee - 1}-{annee}"),
                rendement_t_ha=rendement, source="crda_test" if annee > 2020 else "cereales_propre")
        mois = {f"pluie_mm_prec_{m:02d}": 10 * m for m in (9, 10, 11, 12)}
        mois |= {f"pluie_mm_{m:02d}": 10 if m == 3 else 30 for m in range(1, 6)}  # mars sec (< 20 mm)
        mois |= {"temp_moy_c_03": 12, "temp_moy_c_04": 15, "temp_moy_c_05": 18, "temp_max_c_04": 30,
                 "temp_max_c_05": 35}
        climat = self.dossier / "climat_mensuel.csv"
        with climat.open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(["pcode", "annee", *mois])
            ecrivain.writerow(["TN21", 1982, *mois.values()])
            ecrivain.writerow(["TN21", 2022, *mois.values()])
            ecrivain.writerow(["TN21", 2026, *mois.values()])
        variables = self.dossier / "variables_cereales.csv"
        variables.write_text("culture,pcode,part_irriguee,moyenne_historique\nble_dur,TN21,0.25,1.4\n", encoding="utf-8")

        sortie = StringIO()
        call_command("preparer_dataset_cereales", climat=climat, variables=variables, dossier=self.dossier,
                     stdout=sortie)
        self.assertIn("2 lignes (1982-2022, dont 1 hors DGEDA), 1 lignes sans climat", sortie.getvalue())
        with (self.dossier / "dataset_cereales.csv").open(encoding="utf-8", newline="") as f:
            lignes = list(csv.DictReader(f))
        self.assertEqual([(l["annee"], l["campagne"], l["source"]) for l in lignes],
                         [("1982", "1981-1982", "cereales_propre"), ("2022", "2021-2022", "crda_test")])
        premiere = lignes[0]
        self.assertEqual(premiere["pluie_automne"], "300.0")  # sept. + oct. + nov. de l'année d'avant
        self.assertEqual(premiere["pluie_hiver"], "180.0")  # déc. d'avant + janv. + févr.
        self.assertEqual(premiere["pluie_campagne"], "550.0")
        self.assertEqual(premiere["temp_moy_printemps"], "15.0")
        self.assertEqual(premiere["temp_max_printemps"], "35.0")
        self.assertEqual(premiere["humidite_sol_hiver_printemps"], "")  # manquant : NaN dans le notebook
        self.assertEqual(premiere["nb_mois_secs"], "1.0")  # nov. → avril : seul mars < 20 mm
        self.assertEqual(premiere["part_irriguee"], "0.25")
        with (self.dossier / "climat_cereales.csv").open(encoding="utf-8", newline="") as f:
            self.assertEqual([l["annee"] for l in csv.DictReader(f)], ["1982", "2022", "2026"])

    def test_vide_puis_recharge(self):
        self.ecrire("historique_tomate.csv", COLONNES, [ligne("tomate", "TN31", 2010, 100, 5000)])
        self.importer()
        self.ecrire("historique_tomate.csv", COLONNES, [ligne("tomate", "TN12", 2011, 100, 5000)])
        self.importer()
        self.assertEqual(list(RendementHistorique.objects.values_list("gouvernorat__pcode", flat=True)), ["TN12"])


@patch("prediction.service.codes_actifs", new=lambda: ["tomate"])
class ApiHistoriqueTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("charger_referentiels", stdout=StringIO())
        dossier = Path(tempfile.mkdtemp())
        (dossier / "data").mkdir()
        with (dossier / "data" / "historique_tomate.csv").open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(COLONNES)
            ecrivain.writerows([
                ligne("tomate", "TN31", 2018, 100, 4000),
                ligne("tomate", "TN31", 2019, 100, 6000),
                ligne("tomate", "TN12", 2019, 50, 2500),
            ])
        call_command("importer_historique", dossier=dossier, stdout=StringIO())
        shutil.rmtree(dossier, ignore_errors=True)

    def test_carte_historique_publique(self):
        reponse = self.client.get(reverse("donnees:historique") + "?culture=tomate")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.data["campagne"], "2018-2019")  # par défaut : la dernière
        self.assertEqual(reponse.data["campagnes"], ["2017-2018", "2018-2019"])
        tn31 = next(g for g in reponse.data["gouvernorats"] if g["pcode"] == "TN31")
        self.assertEqual(tn31["moyenne_t_ha"], 50.0)
        self.assertEqual(tn31["ecart_moyenne_pct"], 20.0)
        autre = self.client.get(reverse("donnees:historique") + "?culture=tomate&campagne=2017-2018")
        self.assertEqual([g["pcode"] for g in autre.data["gouvernorats"]], ["TN31"])

    def test_serie_gouvernorat(self):
        reponse = self.client.get(reverse("donnees:historique_gouvernorat", args=["TN31"]) + "?culture=tomate")
        self.assertEqual([p["annee"] for p in reponse.data["serie"]], [2018, 2019])
        self.assertEqual(reponse.data["moyenne_t_ha"], 50.0)

    def test_series_completes(self):
        reponse = self.client.get(reverse("donnees:series") + "?culture=tomate")
        self.assertEqual(reponse.status_code, status.HTTP_200_OK)
        self.assertEqual(reponse.data["moyennes"], {"TN12": 50.0, "TN31": 50.0})
        self.assertEqual(reponse.data["valeurs"][0], ["TN31", 2018, 40.0, 100.0, 4000.0])
        self.assertEqual(len(reponse.data["valeurs"]), 3)

    def test_parametres_invalides(self):
        url = reverse("donnees:historique")
        self.assertEqual(self.client.get(url).status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get(url + "?culture=inconnue").status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(self.client.get(url + "?culture=tomate&campagne=1900").status_code, status.HTTP_400_BAD_REQUEST)
