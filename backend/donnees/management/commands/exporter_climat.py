"""
python manage.py exporter_climat [--source FICHIER] [--dossier CHEMIN]

Écrit le climat mensuel en format lisible, UN FICHIER PAR GOUVERNORAT, dans data/climat/ :
climat_<pcode>_<nom>.csv (une ligne par mois) + LISEZ_MOI.md (variables, sources, normales par gouvernorat).

Source : data/modelling/data/climat_mensuel.csv (lu seulement, jamais modifié), au format « large » utilisé par
le modèle céréales (une ligne par pcode × année, une colonne par variable × mois, et les mêmes colonnes suffixées
« _prec » pour l'année d'avant). Les colonnes « _prec » servent seulement à retrouver les mois de la première année.
"""

import csv
import re
import unicodedata
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from referentiels.models import Gouvernorat
from referentiels.outils_import import lire_csv, nombre

# Variable du fichier source → (colonne écrite, description, unité, source).
VARIABLES = {
    "pluie_mm": ("pluie_mm", "Pluie du mois", "mm", "CHIRPS"),
    "temp_moy_c": ("temp_moy_c", "Température moyenne", "°C", "NASA POWER"),
    "temp_min_c": ("temp_min_c", "Température minimale (minimum absolu du mois)", "°C", "NASA POWER"),
    "temp_max_c": ("temp_max_c", "Température maximale (maximum absolu du mois)", "°C", "NASA POWER"),
    "humidite_rel_pct": ("humidite_air_pct", "Humidité relative de l'air", "%", "NASA POWER"),
    "humidite_sol_racinaire": ("humidite_sol_0_1", "Humidité du sol dans la zone des racines (0 = sec, 1 = saturé)",
                               "0 à 1", "NASA POWER"),
    "rayonnement_kwh_m2_j": ("rayonnement_kwh_m2_j", "Rayonnement solaire moyen par jour", "kWh/m²/jour",
                             "NASA POWER"),
    "vent_2m_m_s": ("vent_2m_m_s", "Vitesse moyenne du vent à 2 m", "m/s", "NASA POWER"),
}
COLONNE = re.compile(r"^(?P<variable>.+?)_(?P<prec>prec_)?(?P<mois>\d{2})$")
NOMS_MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
             "novembre", "décembre"]
NORMALE = (1991, 2020)


def nom_fichier(gouvernorat):
    """climat_TN31_sousse.csv : code + nom sans accents ni espaces."""
    nom = unicodedata.normalize("NFKD", gouvernorat.nom).encode("ascii", "ignore").decode().lower()
    return f"climat_{gouvernorat.pcode}_{re.sub(r'[^a-z0-9]+', '_', nom).strip('_')}.csv"


def campagne(annee, mois):
    """Campagne agricole (septembre → août) d'un mois."""
    debut = annee if mois >= 9 else annee - 1
    return f"{debut}-{debut + 1}"


def mois_par_gouvernorat(lignes):
    """{pcode: {(annee, mois): {variable: valeur}}} à partir du format large."""
    donnees = defaultdict(lambda: defaultdict(dict))
    secours = defaultdict(lambda: defaultdict(dict))  # valeurs « _prec » : année d'avant
    for ligne in lignes:
        pcode, annee = ligne["pcode"].strip(), int(float(ligne["annee"]))
        for colonne, brut in ligne.items():
            trouve = COLONNE.match(colonne or "")
            if not trouve or trouve["variable"] not in VARIABLES:
                continue
            valeur = nombre(brut)
            if valeur is None:
                continue
            if trouve["prec"]:
                secours[pcode][(annee - 1, int(trouve["mois"]))][trouve["variable"]] = valeur
            else:
                donnees[pcode][(annee, int(trouve["mois"]))][trouve["variable"]] = valeur
    for pcode, mois in secours.items():
        for cle, valeurs in mois.items():
            for variable, valeur in valeurs.items():
                donnees[pcode][cle].setdefault(variable, valeur)
    return donnees


class Command(BaseCommand):
    help = "Exporte le climat mensuel dans data/climat/ (un fichier CSV par gouvernorat, une ligne par mois)."

    def add_arguments(self, parser):
        parser.add_argument("--source", type=Path, default=settings.MODELLING_DIR / "data" / "climat_mensuel.csv")
        parser.add_argument("--dossier", type=Path, default=settings.DATA_DIR / "climat")

    def handle(self, *args, source, dossier, **options):
        if not source.is_file():
            raise CommandError(f"Fichier introuvable : {source}")
        gouvernorats = {g.pcode: g for g in Gouvernorat.objects.all()}
        if not gouvernorats:
            raise CommandError("Table des gouvernorats vide : lancez d'abord charger_referentiels.")
        lignes, _ = lire_csv(source)
        donnees = mois_par_gouvernorat(lignes)
        inconnus = sorted(set(donnees) - set(gouvernorats))
        if inconnus:
            raise CommandError(f"pcode inconnu(s) dans {source.name} : {', '.join(inconnus)}")

        dossier.mkdir(parents=True, exist_ok=True)
        for ancien in dossier.glob("climat_*.csv"):  # un nom de gouvernorat changé ne laisse pas de doublon
            ancien.unlink()
        colonnes = ["pcode", "gouvernorat", "annee", "mois", "nom_mois", "campagne"] + [v[0] for v in VARIABLES.values()]
        resume = []
        for pcode in sorted(donnees):
            g, mois = gouvernorats[pcode], donnees[pcode]
            with (dossier / nom_fichier(g)).open("w", encoding="utf-8-sig", newline="") as fichier:
                ecrivain = csv.writer(fichier)
                ecrivain.writerow(colonnes)
                for (annee, m) in sorted(mois):
                    v = mois[(annee, m)]
                    ecrivain.writerow([pcode, g.nom, annee, m, NOMS_MOIS[m - 1], campagne(annee, m)]
                                      + [v.get(variable, "") for variable in VARIABLES])
            resume.append((g, mois))
        (dossier / "LISEZ_MOI.md").write_text(self.sommaire(resume, source), encoding="utf-8")
        self.stdout.write(self.style.SUCCESS(f"{len(resume)} fichiers écrits dans {dossier}."))

    def sommaire(self, resume, source):
        lignes = [
            "# Climat mensuel par gouvernorat",
            "",
            "Un fichier par gouvernorat : `climat_<pcode>_<nom>.csv`, **une ligne par mois** (une colonne par variable).",
            "Valeurs moyennes sur le territoire du gouvernorat. C'est le climat utilisé par le modèle céréales.",
            "",
            f"Fichiers générés le {timezone.localdate():%d/%m/%Y} par `python manage.py exporter_climat` à partir de",
            f"`data/modelling/data/{source.name}` : ne pas les modifier à la main (ils sont réécrits à chaque export).",
            "",
            "## Colonnes",
            "",
            "| colonne | sens | unité | source |",
            "| --- | --- | --- | --- |",
            "| `pcode`, `gouvernorat` | code du gouvernorat (clé de jointure avec la carte et l'historique) et nom | | |",
            "| `annee`, `mois`, `nom_mois` | mois calendaire | | |",
            "| `campagne` | campagne agricole du mois (septembre → août) | | |",
        ]
        for colonne, description, unite, origine in VARIABLES.values():
            lignes.append(f"| `{colonne}` | {description} | {unite} | {origine} |")
        lignes += [
            "",
            "Une case vide = valeur non publiée. Les données NASA POWER s'arrêtent en 2025 ; la pluie CHIRPS va jusqu'au",
            "dernier mois disponible de 2026.",
            "",
            "Sources : **CHIRPS** (Climate Hazards Group, pluie estimée par satellite et stations, 1981 →) et",
            "**NASA POWER** (températures, humidité, rayonnement, vent, humidité du sol, 1981 → 2025).",
            "",
            f"## Gouvernorats (normales {NORMALE[0]}-{NORMALE[1]})",
            "",
            "| fichier | gouvernorat | période | pluie par an (mm) | température moyenne (°C) |",
            "| --- | --- | --- | ---: | ---: |",
        ]
        for g, mois in resume:
            annees = sorted({a for a, _ in mois})
            pluie_an = defaultdict(float)
            nb_mois = defaultdict(int)
            temperatures = []
            for (a, m), v in mois.items():
                if NORMALE[0] <= a <= NORMALE[1]:
                    if "pluie_mm" in v:
                        pluie_an[a] += v["pluie_mm"]
                        nb_mois[a] += 1
                    if "temp_moy_c" in v:
                        temperatures.append(v["temp_moy_c"])
            completes = [p for a, p in pluie_an.items() if nb_mois[a] == 12]
            pluie = f"{sum(completes) / len(completes):.0f}" if completes else "—"
            temperature = f"{sum(temperatures) / len(temperatures):.1f}" if temperatures else "—"
            lignes.append(f"| `{nom_fichier(g)}` | {g.nom} | {annees[0]}-{annees[-1]} | {pluie} | {temperature} |")
        lignes += [
            "",
            "Le climat annuel des modèles d'Ayoub (`data/modelling/data/climat_annuel_ayoub.csv`) n'est pas repris ici :",
            "il est propre à ces modèles (autres sources de pluie, gouvernorat en nom, séparateur `;`).",
            "",
        ]
        return "\n".join(lignes)
