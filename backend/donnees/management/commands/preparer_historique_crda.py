"""
python manage.py preparer_historique_crda [--sortie FICHIER]

Complète l'historique officiel des céréales après 2020 (cereales_propre.csv s'arrête en 2020) avec les
statistiques publiées par les CRDA (Commissariats régionaux au développement agricole, agridata.tn).
Lit les fichiers bruts de RAW_DATA_DIR/raw/autres_cultures/ (jamais modifiés) et écrit
data/processed/historique_cereales_crda.csv, au format des historique_<culture>.csv, que importer_historique lit
ensuite avec les fichiers de data/modelling/.

Règles :
- rendement = production / superficie ENSEMENCÉE (emblavée), comme dans cereales_propre.csv ;
- une année déjà présente dans l'historique officiel (data/modelling/) n'est pas réécrite : l'officiel l'emporte ;
- une superficie très inférieure à l'historique (moins de 60 % de la plus petite superficie officielle des 20
  dernières années du même gouvernorat) est marquée « superficie_hors_plage » (colonne alerte) : la ligne reste dans
  le fichier pour traçabilité mais n'est ni affichée ni utilisée (liste de délégations incomplète, surface récoltée…) ;
- fichiers écartés : Mahdia (années impossibles à dater), et tous ceux qui ne donnent que la production totale des
  céréales, sans culture ni superficie (Béja, Jendouba, Siliana, Nabeul, Ariana, Ben Arous…).
"""

import csv
from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from donnees.management.commands.importer_historique import agreger, fichiers_historique
from referentiels.outils_import import lire_csv, nombre

COLONNES = ["culture", "famille", "gouvernorat", "pcode", "delegation", "niveau", "annee", "saison", "regime",
            "variete", "superficie_ha", "production_t", "rendement_t_ha", "nombre_arbres", "densite_arbres_ha",
            "source", "alerte"]
ANNEES_REFERENCE = 20
ALERTE_SUPERFICIE = "superficie_hors_plage"
PART_MINIMALE = 0.6
# Culture des fichiers CRDA (arabe, abréviations) → code de culture.
CULTURES_ARABE = {"قمح صلب": "ble_dur", "قمح لين": "ble_tendre", "شعير": "orge", "تريتيكال": "triticale"}
REGIMES_ARABE = {"بعلي": "pluvial", "سقوي": "irrigue"}


def lire_zaghouan(dossier):
    """Une feuille par culture ; ligne 1 = années, 2 = production (1000 qx), 5 = superficie emblavée (1000 ha)."""
    import pandas as pd

    feuilles = pd.read_excel(dossier / "crda_zaghouan" / "evolution-des-cereales-pendant-la-periode-1980-2022.xlsx",
                             sheet_name=None, header=None)
    cultures = {"BD": "ble_dur", "Blé Tendre": "ble_tendre", "Orge": "orge", "Triticale": "triticale"}
    for feuille, culture in cultures.items():
        tableau = feuilles[feuille]
        for colonne in range(1, tableau.shape[1]):
            annee, production, superficie = tableau.iat[1, colonne], tableau.iat[2, colonne], tableau.iat[5, colonne]
            if pd.notna(annee) and pd.notna(production) and pd.notna(superficie):
                yield dict(culture=culture, pcode="TN16", gouvernorat="Zaghouan", annee=int(annee),
                           superficie_ha=superficie * 1000, production_t=production * 100, source="crda_zaghouan")


def lire_bizerte(dossier):
    """Une feuille : ligne 5 = années ; superficies (ha) puis productions (qx), une ligne par culture en arabe."""
    import pandas as pd

    tableau = pd.read_excel(dossier / "crda_bizerte" / "evolution-des-cereales-bizerte.xlsx", header=None)
    annees = {c: int(v) for c in range(1, tableau.shape[1])
              if isinstance((v := tableau.iat[5, c]), (int, float)) and pd.notna(v)}
    debut_production = next(r for r in range(tableau.shape[0]) if str(tableau.iat[r, 0]).startswith("الإنت"))
    for arabe, culture in CULTURES_ARABE.items():
        ligne_surface = next(r for r in range(6, debut_production) if str(tableau.iat[r, 0]).strip() == arabe)
        ligne_production = next(r for r in range(debut_production, tableau.shape[0])
                                if str(tableau.iat[r, 0]).strip() == arabe)
        for colonne, annee in annees.items():
            superficie, production = tableau.iat[ligne_surface, colonne], tableau.iat[ligne_production, colonne]
            if pd.notna(superficie) and pd.notna(production):
                yield dict(culture=culture, pcode="TN17", gouvernorat="Bizerte", annee=annee,
                           superficie_ha=float(superficie), production_t=float(production) / 10, source="crda_bizerte")


def lire_sidi_bouzid(dossier):
    """Une ligne par année × délégation × régime (pluvial / irrigué) ; blé dur et orge ; superficies ha, production qx."""
    import pandas as pd

    tableau = pd.read_excel(dossier / "crda_sidi_bouzid"
                            / "repartition-des-superficies-cultivees-et-de-production-des-cereales-si.xlsx")
    for _, l in tableau.iterrows():
        for culture, colonne in (("ble_dur", "ble dur"), ("orge", "orge")):
            yield dict(culture=culture, pcode="TN43", gouvernorat="Sidi Bouzid", annee=int(l["Annee"]),
                       delegation=str(l["Delegation"]).strip(), niveau="delegation",
                       regime=REGIMES_ARABE[str(l["Sec/Irrigue"]).strip()],
                       superficie_ha=float(l[f"Superficie_{colonne}_ha"]),
                       production_t=float(l[f"Production_{colonne}_quintal"]) / 10, source="crda_sidi_bouzid")


def lire_kasserine(dossier):
    """Une ligne par année × délégation (+ une ligne « Total » certaines années, ignorée) ; ha ensemencés, qx."""
    import pandas as pd

    tableau = pd.read_excel(dossier / "crda_kasserine"
                            / "superfice-des-cereales-recoltes-et-ensemences-en-2022-pour-le-gouverno.xls")
    tableau.columns = ["annee", "delegation", "sem_bd", "rec_bd", "prod_bd", "sem_orge", "rec_orge", "prod_orge"]
    for _, l in tableau[tableau.delegation.str.strip() != "Total"].iterrows():
        for culture, suffixe in (("ble_dur", "bd"), ("orge", "orge")):
            yield dict(culture=culture, pcode="TN42", gouvernorat="Kasserine", annee=int(l["annee"]),
                       delegation=str(l["delegation"]).strip(), niveau="delegation",
                       superficie_ha=float(l[f"sem_{suffixe}"]), production_t=float(l[f"prod_{suffixe}"]) / 10,
                       source="crda_kasserine")


def lire_kef(dossier):
    """Campagne 2021-2022 seulement : production (qx) et superficie (ha) par culture en arabe."""
    import pandas as pd

    tableau = pd.read_excel(dossier / "crda_kef" / "statistiques-sur-les-cereales-campagne-agricole-2021-2022.xlsx")
    for _, l in tableau.iterrows():
        culture = CULTURES_ARABE.get(str(l["Activite"]).strip())
        if culture and pd.notna(l["Superficie_ha"]):
            yield dict(culture=culture, pcode="TN23", gouvernorat="Le Kef", annee=int(str(l["Campagne"])[-4:]),
                       superficie_ha=float(l["Superficie_ha"]), production_t=float(l["Production_q"]) / 10,
                       source="crda_kef")


LECTEURS = [lire_zaghouan, lire_bizerte, lire_sidi_bouzid, lire_kasserine, lire_kef]


def chiffree(ligne):
    """Vrai si superficie et production sont des nombres (les fichiers codent les manques par des blancs ou « * »)."""
    return all(isinstance(ligne[c], (int, float)) and ligne[c] == ligne[c] for c in ("superficie_ha", "production_t"))


def historique_officiel(dossier):
    """{(culture, pcode, année): superficie} de l'historique officiel déjà fourni (data/modelling/)."""
    groupes = defaultdict(list)
    for fichier in fichiers_historique(dossier):
        lignes, _ = lire_csv(fichier)
        for l in lignes:
            if (l.get("alerte") or "").strip() or nombre(l["rendement_t_ha"]) is None or not l["pcode"].strip():
                continue
            groupes[(l["culture"].strip(), l["pcode"].strip(), int(float(l["annee"])))].append(l)
    return {cle: agreger(lignes)[0] for cle, lignes in groupes.items()}


def minimum_recent(officiel, culture, pcode):
    """Plus petite superficie officielle des 20 dernières années connues (None si moins de 5 années)."""
    valeurs = sorted(((a, s) for (c, p, a), s in officiel.items() if c == culture and p == pcode and s), reverse=True)
    valeurs = [s for _, s in valeurs[:ANNEES_REFERENCE]]
    return min(valeurs) if len(valeurs) >= 5 else None


class Command(BaseCommand):
    help = "Prépare data/processed/historique_cereales_crda.csv (céréales après 2020, statistiques des CRDA)."

    def add_arguments(self, parser):
        parser.add_argument("--sortie", type=Path,
                            default=settings.PROCESSED_DIR / "historique_cereales_crda.csv")

    def handle(self, *args, sortie, **options):
        dossier = Path(settings.RAW_DATA_DIR) / "raw" / "autres_cultures"
        if not dossier.is_dir():
            raise CommandError(f"Dossier des données brutes introuvable : {dossier} (RAW_DATA_DIR dans .env).")
        officiel = historique_officiel(Path(settings.MODELLING_DIR))

        lignes = [l for lecteur in LECTEURS for l in lecteur(dossier)
                  if (l["culture"], l["pcode"], l["annee"]) not in officiel and chiffree(l)]

        # Contrôle des superficies, sur le total du gouvernorat (somme des délégations et des régimes).
        totaux = defaultdict(float)
        for l in lignes:
            totaux[(l["culture"], l["pcode"], l["annee"])] += l["superficie_ha"]
        alertes = {}
        for cle, superficie in totaux.items():
            minimum = minimum_recent(officiel, cle[0], cle[1])
            if minimum is not None and superficie < PART_MINIMALE * minimum:
                alertes[cle] = ALERTE_SUPERFICIE

        sortie.parent.mkdir(parents=True, exist_ok=True)
        with sortie.open("w", encoding="utf-8", newline="") as fichier:
            ecrivain = csv.DictWriter(fichier, fieldnames=COLONNES)
            ecrivain.writeheader()
            for l in sorted(lignes, key=lambda l: (l["culture"], l["pcode"], l["annee"], l.get("delegation", ""))):
                cle = (l["culture"], l["pcode"], l["annee"])
                rendement = l["production_t"] / l["superficie_ha"] if l["superficie_ha"] else ""
                ecrivain.writerow({
                    "culture": l["culture"], "famille": "cereales", "gouvernorat": l["gouvernorat"],
                    "pcode": l["pcode"], "delegation": l.get("delegation", ""), "niveau": l.get("niveau", "gouvernorat"),
                    "annee": l["annee"], "saison": "annuelle", "regime": l.get("regime", "tous_regimes"),
                    "variete": "standard", "superficie_ha": round(l["superficie_ha"], 1),
                    "production_t": round(l["production_t"], 1),
                    "rendement_t_ha": round(rendement, 4) if rendement != "" else "",
                    "nombre_arbres": "", "densite_arbres_ha": "", "source": l["source"], "alerte": alertes.get(cle, ""),
                })

        self.stdout.write(f"{len(lignes)} ligne(s) écrite(s) dans {sortie} :")
        for cle in sorted(totaux):
            culture, pcode, annee = cle
            production = sum(l["production_t"] for l in lignes if (l["culture"], l["pcode"], l["annee"]) == cle)
            superficie = totaux[cle]
            rendement = f"{production / superficie:.2f} t/ha" if superficie else "superficie nulle"
            etat = f"  ← {alertes[cle]} (minimum officiel {minimum_recent(officiel, culture, pcode):.0f} ha)" \
                if cle in alertes else ""
            self.stdout.write(f"  {culture:<11} {pcode} {annee} : {superficie:>8.0f} ha · {rendement}{etat}")
        self.stdout.write(self.style.SUCCESS(
            f"{len(totaux) - len(alertes)} valeur(s) gouvernorat × année utilisable(s), {len(alertes)} écartée(s)."))
