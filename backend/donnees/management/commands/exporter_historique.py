"""
python manage.py exporter_historique [--dossier CHEMIN]

Écrit l'historique officiel affiché sur la carte, UN FICHIER PAR CULTURE, dans data/historique/ :
historique_<culture>.csv + LISEZ_MOI.md (sommaire : cultures, gouvernorats, années, sources).

Ce sont les valeurs de la base après importer_historique (règles d'agrégation et lignes en alerte déjà
appliquées) : une ligne par gouvernorat × année de récolte. Jamais d'estimation du modèle ni de prévision.
Fichiers lisibles dans un tableur (UTF-8 avec BOM) et réimportables tels quels :
python manage.py importer_historique --dossier ../data/historique
"""

import csv
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from donnees.models import RendementHistorique
from referentiels.models import Culture

COLONNES = ["culture", "nom_culture", "pcode", "gouvernorat", "campagne", "annee", "superficie_ha", "production_t",
            "rendement_t_ha", "source"]
NIVEAUX = {
    "regional": "prévision régionale",
    "regional_indicatif": "prévision indicative",
    "national": "tendance nationale",
    "historique": "historique seulement",
}


def organismes(sources):
    """Organismes d'origine lisibles à partir des noms de fichiers sources (codes CRDA, DGEDA, jeux agridata)."""
    trouves = set()
    for s in sources:
        bas = s.lower()
        if "crda" in bas or bas.startswith(("sb_", "monastir", "tunis_")):
            trouves.add("CRDA")
        elif "dgpa" in bas:
            trouves.add("DGPA")
        elif "dgeda" in bas or bas == "cereales_propre":
            trouves.add("DGEDA")
        else:
            trouves.add("agridata.tn")
    return ", ".join(sorted(trouves))


def arrondi(valeur, chiffres):
    return "" if valeur is None else round(valeur, chiffres)


class Command(BaseCommand):
    help = "Exporte l'historique officiel de la base dans data/historique/ (un fichier CSV par culture)."

    def add_arguments(self, parser):
        parser.add_argument("--dossier", type=Path, default=settings.DATA_DIR / "historique")

    def handle(self, *args, dossier, **options):
        lignes = RendementHistorique.objects.select_related("culture", "gouvernorat", "campagne").order_by(
            "culture__code", "gouvernorat__pcode", "annee")
        if not lignes.exists():
            raise CommandError("Historique vide : lancez d'abord charger_referentiels puis importer_historique.")
        par_culture = defaultdict(list)
        for h in lignes:
            par_culture[h.culture.code].append(h)

        dossier.mkdir(parents=True, exist_ok=True)
        for ancien in dossier.glob("historique_*.csv"):  # une culture disparue ne laisse pas de fichier périmé
            ancien.unlink()
        for code, valeurs in par_culture.items():
            with (dossier / f"historique_{code}.csv").open("w", encoding="utf-8-sig", newline="") as fichier:
                ecrivain = csv.writer(fichier)
                ecrivain.writerow(COLONNES)
                for h in valeurs:
                    ecrivain.writerow([
                        code, h.culture.nom, h.gouvernorat.pcode, h.gouvernorat.nom, h.campagne.libelle, h.annee,
                        arrondi(h.superficie_ha, 1), arrondi(h.production_t, 1), arrondi(h.rendement_t_ha, 4), h.source,
                    ])
        (dossier / "LISEZ_MOI.md").write_text(self.sommaire(par_culture), encoding="utf-8")

        total = sum(len(v) for v in par_culture.values())
        self.stdout.write(self.style.SUCCESS(f"{len(par_culture)} fichiers écrits dans {dossier} ({total} valeurs)."))

    def sommaire(self, par_culture):
        cultures = {c.code: c for c in Culture.objects.select_related("categorie")}
        ordre = sorted(par_culture, key=lambda c: (cultures[c].categorie.nom, cultures[c].nom))
        lignes = [
            "# Historique officiel des rendements (données de la carte)",
            "",
            "Un fichier par culture : `historique_<culture>.csv`, une ligne par **gouvernorat × année de récolte**.",
            "Ce sont exactement les valeurs affichées sur la carte et dans la fiche région (rendements officiels",
            "passés, jamais une prévision ni une estimation du modèle).",
            "",
            f"Fichiers générés le {timezone.localdate():%d/%m/%Y} par `python manage.py exporter_historique` : ne pas les",
            "modifier à la main (ils sont réécrits à chaque export).",
            "",
            "## Colonnes",
            "",
            "| colonne | sens |",
            "| --- | --- |",
            "| `culture`, `nom_culture` | code et nom de la culture |",
            "| `pcode`, `gouvernorat` | code du gouvernorat (TN11…TN63, clé de jointure avec la carte) et son nom |",
            "| `campagne`, `annee` | campagne agricole (septembre → août) et année de la récolte (2020 = 2019-2020) |",
            "| `superficie_ha`, `production_t` | superficie (ha) et production (t), vides si la source ne les donne pas |",
            "| `rendement_t_ha` | rendement = production / superficie (t/ha) |",
            "| `source` | fichier ou organisme d'origine (DGEDA, CRDA…) |",
            "",
            "## Cultures",
            "",
            "| fichier | culture | catégorie | prévision | gouvernorats | années | valeurs | organismes |",
            "| --- | --- | --- | --- | ---: | --- | ---: | --- |",
        ]
        for code in ordre:
            valeurs, c = par_culture[code], cultures[code]
            annees = [h.annee for h in valeurs]
            sources = sorted({s.strip() for h in valeurs for s in h.source.split(",") if s.strip()})
            lignes.append(
                f"| `historique_{code}.csv` | {c.nom} | {c.categorie.nom} | {NIVEAUX.get(c.niveau, c.niveau)} | "
                f"{len({h.gouvernorat_id for h in valeurs})} | {min(annees)}-{max(annees)} | {len(valeurs)} | "
                f"{organismes(sources)} |"
            )
        lignes += [
            "",
            "## D'où viennent ces valeurs",
            "",
            "- `data/modelling/data/` : fichiers fournis avec les modèles (`cereales_propre.csv` pour blé dur, blé tendre",
            "  et orge 1980-2020 ; `historique_<culture>.csv` des autres cultures, détail par délégation, saison et",
            "  régime). Les lignes avec une alerte (valeur douteuse) sont exclues.",
            "- `data/processed/historique_cereales_crda.csv` : céréales après 2020, statistiques des CRDA",
            "  (`python manage.py preparer_historique_crda`).",
            "- Agrégation au gouvernorat : ligne du gouvernorat si elle existe, sinon somme des délégations ; somme des",
            "  régimes (irrigué + sec) et des saisons ; rendement = production totale / superficie totale.",
            "",
            "## Afficher ces données sur la carte (base locale)",
            "",
            "La carte lit la base PostgreSQL, pas ces fichiers. Après un `git pull`, dans `backend/` :",
            "",
            "```",
            "pip install -r requirements.txt",
            "python manage.py migrate",
            "python manage.py charger_referentiels",
            "python manage.py importer_historique",
            "python manage.py importer_predictions",
            "```",
            "",
            "`importer_historique` relit les fichiers sources ci-dessus. Ces fichiers-ci peuvent aussi être importés",
            "directement : `python manage.py importer_historique --dossier ../data/historique`.",
            "",
        ]
        return "\n".join(lignes)
