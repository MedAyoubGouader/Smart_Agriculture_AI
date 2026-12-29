"""
python manage.py preparer_dataset_cereales [--climat FICHIER] [--variables FICHIER] [--dossier CHEMIN]

Prépare les deux fichiers d'entrée du notebook du modèle céréales, dans data/processed/ :
- dataset_cereales.csv : une ligne par culture × gouvernorat × année de récolte (rendement officiel)
  + les 8 variables de climat de la campagne + part_irriguee ;
- climat_cereales.csv : les 8 variables de climat par gouvernorat et année de récolte (années à prédire comprises).

Sources (lues seulement) :
- rendements : la table RendementHistorique (ce que montre la carte : DGEDA 1980-2020 + chiffres CRDA après 2020,
  lignes en alerte déjà écartées) → lancer importer_historique avant ;
- climat : data/modelling/data/climat_mensuel.csv, avec les MÊMES calculs que le service de prédiction
  (prediction/service/climat_mensuel.py), pour que l'entraînement et le formulaire voient les mêmes variables ;
- part_irriguee : data/modelling/data/variables_cereales.csv (qui donne aussi la liste des cultures).

Une année sans climat (avant 1982) est laissée de côté. Une valeur de climat manquante reste vide (NaN dans le
notebook, remplacée par la médiane dans le pipeline du modèle).
"""

import csv
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from prediction.service.climat_mensuel import CLIMAT, _nan
from referentiels.outils_import import lire_csv, nombre

from ...models import RendementHistorique

COLONNES_DATASET = ["culture", "pcode", "gouvernorat", "annee", "campagne", "superficie_ha", "production_t",
                    "rendement_t_ha", "source", *CLIMAT, "part_irriguee"]
COLONNES_CLIMAT = ["pcode", "annee", *CLIMAT]


def variables_climat(chemin):
    """{(pcode, année de récolte): {variable: valeur}} calculé sur chaque ligne de climat_mensuel.csv."""
    lignes, _ = lire_csv(chemin)
    climat = {}
    for ligne in lignes:
        valeurs = {k: nombre(v) for k, v in ligne.items() if k not in ("pcode", "annee")}
        cle = (ligne["pcode"].strip(), int(float(ligne["annee"])))
        climat[cle] = {nom: calcul(valeurs) for nom, calcul in CLIMAT.items()}
    return climat


def texte(v):
    if v is None or _nan(v):
        return ""
    return str(round(v, 6)) if isinstance(v, float) else str(v)


class Command(BaseCommand):
    help = "Prépare dataset_cereales.csv et climat_cereales.csv (entrées du notebook du modèle céréales)."

    def add_arguments(self, parser):
        donnees = Path(settings.MODELLING_DIR) / "data"
        parser.add_argument("--climat", type=Path, default=donnees / "climat_mensuel.csv")
        parser.add_argument("--variables", type=Path, default=donnees / "variables_cereales.csv")
        parser.add_argument("--dossier", type=Path, default=Path(settings.PROCESSED_DIR))

    def handle(self, *args, climat, variables, dossier, **options):
        for chemin in (climat, variables):
            if not chemin.exists():
                raise CommandError(f"Fichier introuvable : {chemin}")
        climat = variables_climat(climat)
        lignes_variables, _ = lire_csv(variables)
        part_irriguee = {(l["culture"].strip(), l["pcode"].strip()): nombre(l.get("part_irriguee"))
                         for l in lignes_variables}
        cultures = sorted({c for c, _ in part_irriguee})

        historique = (RendementHistorique.objects.filter(culture__code__in=cultures)
                      .select_related("culture", "gouvernorat", "campagne")
                      .order_by("culture__code", "gouvernorat__pcode", "annee"))
        if not historique.exists():
            raise CommandError("Aucun rendement en base pour " + ", ".join(cultures)
                               + " : lancez d'abord importer_historique.")

        dataset, sans_climat = [], 0
        for h in historique:
            pcode = h.gouvernorat.pcode
            if (pcode, h.annee) not in climat:
                sans_climat += 1
                continue
            dataset.append([h.culture.code, pcode, h.gouvernorat.nom, h.annee, h.campagne.libelle,
                            h.superficie_ha, h.production_t, h.rendement_t_ha, h.source,
                            *climat[(pcode, h.annee)].values(), part_irriguee.get((h.culture.code, pcode))])

        dossier.mkdir(parents=True, exist_ok=True)
        self.ecrire(dossier / "dataset_cereales.csv", COLONNES_DATASET, dataset)
        self.ecrire(dossier / "climat_cereales.csv", COLONNES_CLIMAT,
                    [[p, a, *v.values()] for (p, a), v in sorted(climat.items())])

        annees = [l[3] for l in dataset]
        recents = sum(1 for l in dataset if not l[8].startswith("cereales_propre"))
        self.stdout.write(self.style.SUCCESS(
            f"dataset_cereales.csv : {len(dataset)} lignes ({min(annees)}-{max(annees)}, "
            f"dont {recents} hors DGEDA), {sans_climat} lignes sans climat laissées de côté."
        ))
        annees_climat = [a for _, a in climat]
        self.stdout.write(f"climat_cereales.csv : {len(climat)} lignes ({min(annees_climat)}-{max(annees_climat)}).")

    @staticmethod
    def ecrire(chemin, colonnes, lignes):
        with chemin.open("w", encoding="utf-8", newline="") as f:
            ecrivain = csv.writer(f)
            ecrivain.writerow(colonnes)
            ecrivain.writerows([texte(v) for v in l] for l in lignes)
