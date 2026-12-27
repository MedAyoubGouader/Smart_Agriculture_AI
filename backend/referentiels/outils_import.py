"""
Outils communs aux commandes d'import (importer_historique, importer_predictions).

Aucun code n'est propre à une culture : une culture inconnue rencontrée dans un fichier est créée
automatiquement (nom tiré du code, catégorie tirée de la « famille » quand le fichier en donne une),
puis signalée pour qu'on complète son nom dans data/referentiels/cultures.csv.
"""

import csv
import re
from datetime import date

from django.core.management.base import CommandError

from .models import Categorie, Culture, Gouvernorat, SaisonAgricole

CATEGORIE_PAR_DEFAUT = "autres"
# « famille » des fichiers d'historique → code de catégorie, quand les deux noms diffèrent.
FAMILLES = {"arboriculture": "arboriculture_fruitiere", "cereale": "cereales", "legumineuse": "legumineuses"}
VALEURS_MANQUANTES = {"", "*", "nan", "NaN", "None", "-"}
FORMAT_CAMPAGNE = re.compile(r"^(\d{4})-(\d{4})$")


def lire_csv(chemin):
    """Lignes d'un CSV (séparateur virgule, UTF-8 avec ou sans BOM) sous forme de dictionnaires."""
    with chemin.open(encoding="utf-8-sig", newline="") as fichier:
        lecteur = csv.DictReader(fichier)
        return [l for l in lecteur], [c.strip() for c in (lecteur.fieldnames or [])]


def entete(chemin):
    with chemin.open(encoding="utf-8-sig", newline="") as fichier:
        return [c.strip() for c in next(csv.reader(fichier), [])]


def nombre(valeur):
    """Décimal ou None pour une valeur manquante (vide, espaces, « * »)."""
    if valeur is None or valeur.strip() in VALEURS_MANQUANTES:
        return None
    return float(valeur.strip().replace(",", "."))


class Referentiels:
    """Cache des tables de référence pendant un import, avec création des cultures et campagnes manquantes."""

    def __init__(self):
        self.gouvernorats = {g.pcode: g for g in Gouvernorat.objects.all()}
        self.cultures = {c.code: c for c in Culture.objects.select_related("categorie")}
        self.campagnes = {s.libelle: s for s in SaisonAgricole.objects.all()}
        self.cultures_creees = []

    def gouvernorat(self, pcode, ou):
        pcode = (pcode or "").strip()
        if not pcode:
            return None
        if pcode not in self.gouvernorats:
            raise CommandError(f"{ou} : pcode inconnu « {pcode} » (voir data/geo/gouvernorats_reference.csv).")
        return self.gouvernorats[pcode]

    def culture(self, code, famille=""):
        code = code.strip()
        if not code:
            raise CommandError("Code de culture vide.")
        if code not in self.cultures:
            famille = (famille or "").strip()
            code_categorie = FAMILLES.get(famille, famille)
            categorie = Categorie.objects.filter(code=code_categorie).first() if code_categorie else None
            if categorie is None:
                categorie, _ = Categorie.objects.get_or_create(
                    code=CATEGORIE_PAR_DEFAUT, defaults={"nom": "Autres cultures"}
                )
            self.cultures[code] = Culture.objects.create(
                code=code, nom=code.replace("_", " ").capitalize(), categorie=categorie,
                niveau=Culture.Niveau.HISTORIQUE, ordre=900,
            )
            self.cultures_creees.append(code)
        return self.cultures[code]

    def campagne(self, libelle, ou=""):
        libelle = libelle.strip()
        trouve = FORMAT_CAMPAGNE.match(libelle)
        if not trouve or int(trouve[2]) != int(trouve[1]) + 1:
            raise CommandError(f"{ou} : campagne invalide « {libelle} » (format attendu : 2025-2026).")
        if libelle not in self.campagnes:
            debut = int(trouve[1])
            self.campagnes[libelle], _ = SaisonAgricole.objects.get_or_create(
                libelle=libelle, defaults={"date_debut": date(debut, 9, 1), "date_fin": date(debut + 1, 8, 31)}
            )
        return self.campagnes[libelle]

    def campagne_de_recolte(self, annee):
        """Année de récolte 2020 → campagne 2019-2020."""
        return self.campagne(f"{annee - 1}-{annee}")
