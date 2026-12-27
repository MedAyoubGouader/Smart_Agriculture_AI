"""
Seeder des tables de référence : python manage.py charger_referentiels

Sources (dans le dépôt, aucune donnée brute) :
- data/geo/gouvernorats_reference.csv : les 24 gouvernorats (pcode, noms FR/AR, région, alias) ;
- data/referentiels/categories.csv et cultures.csv : catégories, noms des cultures et niveau de départ
  (les codes de culture sont ceux des fichiers de data/modelling/) ;
- campagnes agricoles générées de 1980-1981 à la campagne en prévision (septembre → août).

La commande peut être relancée sans risque : chaque ligne est créée ou mise à jour (pas de doublon).
"""

import csv
from datetime import date

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from referentiels.models import Categorie, Culture, Gouvernorat, SaisonAgricole

PREMIERE_CAMPAGNE = 1981  # 1980-1981 : début des séries agricoles
DERNIERE_CAMPAGNE = 2026  # 2025-2026 : campagne en prévision


def lire_csv(chemin):
    if not chemin.exists():
        raise CommandError(f"Fichier introuvable : {chemin}")
    with chemin.open(encoding="utf-8-sig", newline="") as fichier:
        return list(csv.DictReader(fichier))


class Command(BaseCommand):
    help = "Charge (ou met à jour) les gouvernorats, catégories, cultures et campagnes agricoles."

    @transaction.atomic
    def handle(self, *args, **options):
        dossier = settings.DATA_DIR

        for ligne in lire_csv(dossier / "geo" / "gouvernorats_reference.csv"):
            Gouvernorat.objects.update_or_create(
                pcode=ligne["pcode"].strip(),
                defaults={
                    "nom": ligne["nom"].strip(),
                    "nom_ar": ligne["nom_ar"].strip(),
                    "region": ligne["region"].strip(),
                    "alias": ligne["alias_sources"].strip(),
                },
            )

        categories = {}
        for ligne in lire_csv(dossier / "referentiels" / "categories.csv"):
            categorie, _ = Categorie.objects.update_or_create(
                code=ligne["code"].strip(), defaults={"nom": ligne["nom"].strip()}
            )
            categories[categorie.code] = categorie

        niveaux = set(Culture.Niveau.values)
        for ligne in lire_csv(dossier / "referentiels" / "cultures.csv"):
            code_categorie, niveau = ligne["categorie"].strip(), ligne["niveau"].strip()
            if code_categorie not in categories:
                raise CommandError(f"Culture {ligne['code']} : catégorie inconnue « {code_categorie} ».")
            if niveau not in niveaux:
                raise CommandError(f"Culture {ligne['code']} : niveau inconnu « {niveau} ».")
            # Le niveau du CSV n'est qu'une valeur de départ : le vrai niveau vient des fichiers du modèle
            # (commande importer_predictions), il n'est donc pas écrasé si la culture existe déjà.
            Culture.objects.update_or_create(
                code=ligne["code"].strip(),
                defaults={
                    "nom": ligne["nom"].strip(),
                    "categorie": categories[code_categorie],
                    "ordre": int(ligne["ordre"] or 0),
                },
                create_defaults={
                    "nom": ligne["nom"].strip(),
                    "categorie": categories[code_categorie],
                    "ordre": int(ligne["ordre"] or 0),
                    "niveau": niveau,
                },
            )

        for annee in range(PREMIERE_CAMPAGNE, DERNIERE_CAMPAGNE + 1):
            SaisonAgricole.objects.update_or_create(
                libelle=f"{annee - 1}-{annee}",
                defaults={"date_debut": date(annee - 1, 9, 1), "date_fin": date(annee, 8, 31)},
            )

        self.stdout.write(self.style.SUCCESS(
            f"Référentiels chargés : {Gouvernorat.objects.count()} gouvernorats, "
            f"{Categorie.objects.count()} catégories, {Culture.objects.count()} cultures, "
            f"{SaisonAgricole.objects.count()} campagnes."
        ))
