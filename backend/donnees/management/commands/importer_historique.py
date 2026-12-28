"""
python manage.py importer_historique [--dossier CHEMIN ...] [--simulation]

Vide puis recharge la table des rendements officiels passés à partir de data/modelling/ (sorties de Colab) puis
de data/processed/ (compléments préparés, ex. historique_cereales_crda.csv par preparer_historique_crda).
Les fichiers sont découverts automatiquement : tout CSV dont l'en-tête contient au moins
culture, pcode, annee et rendement_t_ha (ex. cereales_propre.csv, historique_<culture>.csv).

Règles (aucune n'est propre à une culture) :
- une ligne dont la colonne « alerte » n'est pas vide est ignorée (ni affichée, ni utilisée dans un calcul) ;
- une culture × gouvernorat × année vient d'un seul dossier : le premier qui la contient (data/modelling/ avant
  data/processed/), pour ne jamais additionner deux sources du même chiffre ;
- pour une culture × gouvernorat × année, on prend les lignes au niveau gouvernorat, sinon la somme des
  délégations ;
- dans chaque saison, la ligne « tous_regimes » quand elle existe, sinon la somme des régimes
  (irrigué + pluvial…) ; puis la somme des saisons ;
- rendement = production totale / superficie totale (moyenne des rendements si une surface manque).
Les fichiers ne sont jamais modifiés.
"""

from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from donnees.models import RendementHistorique
from referentiels.outils_import import Referentiels, entete, lire_csv, nombre

COLONNES_MINIMALES = {"culture", "pcode", "annee", "rendement_t_ha"}
TOUS_REGIMES = "tous_regimes"


def fichiers_historique(dossier):
    """CSV du dossier (et de son sous-dossier data/) qui ont les colonnes d'un historique de rendement."""
    candidats = sorted({*dossier.glob("*.csv"), *(dossier / "data").glob("*.csv")})
    return [f for f in candidats if COLONNES_MINIMALES <= set(entete(f))]


def agreger(lignes):
    """Une valeur (superficie, production, rendement) à partir des lignes d'une culture × gouvernorat × année."""
    niveau_gouv = [l for l in lignes if (l.get("niveau") or "gouvernorat").strip() == "gouvernorat"]
    retenues = niveau_gouv or lignes
    groupes = defaultdict(list)
    for l in retenues:
        groupes[((l.get("delegation") or "").strip(), (l.get("saison") or "").strip())].append(l)
    choisies = []
    for groupe in groupes.values():
        tous = [l for l in groupe if (l.get("regime") or TOUS_REGIMES).strip() == TOUS_REGIMES]
        choisies.extend(tous or groupe)

    superficies = [nombre(l.get("superficie_ha")) for l in choisies]
    productions = [nombre(l.get("production_t")) for l in choisies]
    if all(v is not None for v in superficies + productions) and sum(superficies) > 0:
        superficie, production = sum(superficies), sum(productions)
        return superficie, production, production / superficie
    rendements = [nombre(l["rendement_t_ha"]) for l in choisies]
    superficie = sum(superficies) if all(v is not None for v in superficies) else None
    production = sum(productions) if all(v is not None for v in productions) else None
    return superficie, production, sum(rendements) / len(rendements)


class Command(BaseCommand):
    help = "Vide puis recharge les rendements officiels passés (historique de la carte) depuis data/modelling/."

    def add_arguments(self, parser):
        parser.add_argument("--dossier", type=Path, nargs="+", default=[settings.MODELLING_DIR, settings.PROCESSED_DIR],
                            help="Dossiers lus dans l'ordre de priorité (défaut : MODELLING_DIR puis PROCESSED_DIR).")
        parser.add_argument("--simulation", action="store_true",
                            help="Vérifie les fichiers et affiche le bilan sans rien enregistrer.")

    def handle(self, *args, dossier, simulation, **options):
        dossiers = [dossier] if isinstance(dossier, (str, Path)) else list(dossier)
        dossiers = [Path(d) for d in dossiers]
        if not dossiers[0].is_dir():
            raise CommandError(f"Dossier introuvable : {dossiers[0]}")
        # Rang de priorité de chaque fichier = rang de son dossier (un dossier facultatif absent est ignoré).
        rangs = {f: rang for rang, d in enumerate(dossiers) if d.is_dir() for f in fichiers_historique(d)}
        fichiers = list(rangs)
        if not fichiers:
            raise CommandError(f"Aucun fichier d'historique dans {dossiers[0]}.")

        with transaction.atomic():
            ref = Referentiels()
            groupes, ignorees = defaultdict(list), defaultdict(int)
            for fichier in fichiers:
                lignes, _ = lire_csv(fichier)
                for numero, ligne in enumerate(lignes, start=2):
                    ou = f"{fichier.name} ligne {numero}"
                    if (ligne.get("alerte") or "").strip():
                        ignorees[ligne["culture"].strip()] += 1
                        continue
                    try:
                        rendement = nombre(ligne["rendement_t_ha"])
                        annee = int(float(ligne["annee"]))
                    except ValueError as erreur:
                        raise CommandError(f"{ou} : valeur invalide ({erreur}).") from erreur
                    if rendement is None or not ligne["pcode"].strip():
                        ignorees[ligne["culture"].strip()] += 1
                        continue
                    culture = ref.culture(ligne["culture"], ligne.get("famille", ""))
                    gouvernorat = ref.gouvernorat(ligne["pcode"], ou)
                    groupes[(culture.code, gouvernorat.pcode, annee)].append(
                        {**ligne, "_source": fichier.stem, "_rang": rangs[fichier]})

            objets = []
            for (code, pcode, annee), lignes in groupes.items():
                premier = min(l["_rang"] for l in lignes)
                lignes = [l for l in lignes if l["_rang"] == premier]
                superficie, production, rendement = agreger(lignes)
                sources = sorted({(l.get("source") or l["_source"]).strip() for l in lignes})
                objets.append(RendementHistorique(
                    culture=ref.cultures[code], gouvernorat=ref.gouvernorats[pcode], annee=annee,
                    campagne=ref.campagne_de_recolte(annee), superficie_ha=superficie, production_t=production,
                    rendement_t_ha=round(rendement, 4), source=", ".join(sources)[:100],
                ))

            RendementHistorique.objects.all().delete()
            RendementHistorique.objects.bulk_create(objets, batch_size=1000)
            self.bilan(fichiers, objets, ignorees, ref)
            if simulation:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("Simulation : rien n'a été enregistré."))

    def bilan(self, fichiers, objets, ignorees, ref):
        par_culture = defaultdict(list)
        for o in objets:
            par_culture[o.culture.code].append(o)
        self.stdout.write(f"{len(fichiers)} fichier(s) lu(s) :")
        for code, liste in sorted(par_culture.items()):
            annees = [o.annee for o in liste]
            self.stdout.write(
                f"  {code:<16} {len(liste):>5} valeurs · {len({o.gouvernorat_id for o in liste}):>2} gouvernorats · "
                f"{min(annees)}-{max(annees)} · {ignorees.get(code, 0)} ligne(s) en alerte ou incomplète(s) ignorée(s)"
            )
        for code in ref.cultures_creees:
            self.stdout.write(self.style.WARNING(
                f"  Culture « {code} » créée automatiquement : compléter son nom et sa catégorie dans "
                "data/referentiels/cultures.csv, puis relancer charger_referentiels."
            ))
        self.stdout.write(self.style.SUCCESS(f"Historique importé : {len(objets)} valeurs."))
