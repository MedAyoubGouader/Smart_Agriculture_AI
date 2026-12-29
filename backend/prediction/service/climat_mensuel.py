"""
Adaptateur « variables fixes + climat mensuel » (aujourd'hui : modèle céréales, blé dur / blé tendre / orge).

Découverte, sans nom de culture dans le code :
- chaque fichier `data/variables_<groupe>.csv` (colonnes `culture, pcode` + variables fixes du modèle, par
  ex. `part_irriguee, moyenne_historique`) décrit un modèle ;
- le fichier du modèle est `modele/modele_<version_modele>.joblib` (version lue dans les métriques importées),
  à défaut le dernier `modele/modele_<groupe>*.joblib` ;
- les colonnes attendues sont lues dans le modèle lui-même (`feature_names_in_`) : `culture`, `annee`,
  les variables du fichier et les variables de climat calculées depuis `data/climat_mensuel.csv`
  pour la ligne (pcode, année de récolte). `_prec_` = mois de l'année d'avant.

Une valeur manquante reste NaN : le pipeline du modèle la remplace par la médiane de son entraînement.
Une ligne sans `moyenne_historique` = gouvernorat non fiable (< 15 ans de données) : pas de prévision.
"""

import csv
import json
import math
from functools import lru_cache
from statistics import mean

from referentiels.outils_import import lire_csv, nombre

from ..models import MetriqueModele
from .base import LIBELLES, Champ, Entree, Indisponible, ModelePredictif, ReponseInvalide, appeler, charger_modele

NAN = math.nan
# Variables du fichier qui peuvent manquer (NaN accepté par le modèle) ; les autres sont obligatoires.
FACULTATIVES = {"part_irriguee"}
ANNEES_NORMALE = range(1991, 2021)  # « normale » climatique affichée à côté de la valeur de l'année


def _nan(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def somme(*v):
    return NAN if any(_nan(x) for x in v) else float(sum(v))


def moyenne(*v):
    ok = [x for x in v if not _nan(x)]
    return float(mean(ok)) if ok else NAN


def maximum(*v):
    ok = [x for x in v if not _nan(x)]
    return float(max(ok)) if ok else NAN


def nb_secs(*v, seuil=20):
    return NAN if any(_nan(x) for x in v) else float(sum(1 for x in v if x < seuil))


def _pluie(l, *mois, prec=False):
    return [l.get(f"pluie_mm_{'prec_' if prec else ''}{m:02d}") for m in mois]


# Variables de climat connues : nom de colonne du modèle → calcul sur une ligne de climat_mensuel.csv.
CLIMAT = {
    "pluie_automne": lambda l: somme(*_pluie(l, 9, 10, 11, prec=True)),
    "pluie_hiver": lambda l: somme(*_pluie(l, 12, prec=True), *_pluie(l, 1, 2)),
    "pluie_printemps": lambda l: somme(*_pluie(l, 3, 4, 5)),
    "pluie_campagne": lambda l: somme(
        *_pluie(l, 9, 10, 11, 12, prec=True), *_pluie(l, 1, 2, 3, 4, 5)
    ),
    "temp_moy_printemps": lambda l: moyenne(*(l.get(f"temp_moy_c_{m:02d}") for m in (3, 4, 5))),
    "temp_max_printemps": lambda l: maximum(l.get("temp_max_c_04"), l.get("temp_max_c_05")),
    "humidite_sol_hiver_printemps": lambda l: moyenne(*(l.get(f"humidite_sol_racinaire_{m:02d}") for m in (1, 2, 3, 4))),
    "nb_mois_secs": lambda l: nb_secs(*_pluie(l, 11, 12, prec=True), *_pluie(l, 1, 2, 3, 4)),
}


@lru_cache(maxsize=4)
def _climat(chemin, date_modification):
    """{(pcode, année): {colonne: valeur}} pour tout le fichier (≈ 1 Mo, lu une fois)."""
    index = {}
    with open(chemin, encoding="utf-8-sig", newline="") as f:
        for ligne in csv.DictReader(f):
            cle = (ligne.pop("pcode").strip(), int(float(ligne.pop("annee"))))
            index[cle] = {k: nombre(v) for k, v in ligne.items()}
    return index


class ModeleClimatMensuel(ModelePredictif):
    methode = "Modèle régional (climat mensuel de la campagne)"

    def __init__(self, source):
        super().__init__(source)  # data/variables_<groupe>.csv
        self.dossier = source.parent.parent
        self.groupe = source.stem.removeprefix("variables_")
        # Empreintes SHA-256 des modèles versionnés : un fichier listé n'est chargé que s'il est intact.
        manifeste = self.dossier / "modele" / "integrite.json"
        self.empreintes = json.loads(manifeste.read_text(encoding="utf-8")) if manifeste.exists() else {}
        lignes, colonnes = lire_csv(source)
        self.variables = [c for c in colonnes if c not in ("culture", "pcode")]
        self.lignes = {
            (l["culture"].strip(), l["pcode"].strip()): {c: nombre(l.get(c)) for c in self.variables} for l in lignes
        }

    # --- Découverte ------------------------------------------------------------------------------
    def cultures(self):
        return {c for c, _ in self.lignes}

    def _complete(self, valeurs):
        return all(not _nan(valeurs.get(c)) for c in self.variables if c not in FACULTATIVES)

    def gouvernorats(self, culture):
        return sorted(p for (c, p), v in self.lignes.items() if c == culture and self._complete(v))

    fichier_deploye = None
    empreinte = None

    def chemin_modele(self, culture=None):
        """Fichier de la version importée (métriques), à défaut le dernier modele_<groupe>*.joblib.
        Fixe aussi l'empreinte attendue (integrite.json), sauf pour un modèle publié depuis l'administration."""
        if self.fichier_deploye:
            return self.fichier_deploye
        chemin = self._chemin_version()
        self.empreinte = self.empreintes.get(chemin.name)
        return chemin

    def _chemin_version(self):
        versions = MetriqueModele.objects.filter(culture__code__in=self.cultures()).values_list(
            "version_modele", flat=True
        )
        for version in versions:
            chemin = self.dossier / "modele" / f"modele_{version}.joblib"
            if chemin.exists():
                return chemin
        candidats = sorted((self.dossier / "modele").glob(f"modele_{self.groupe}*.joblib"))
        if not candidats:
            raise Indisponible("Le fichier du modèle est absent du serveur : prévision impossible pour l'instant.")
        return candidats[-1]

    def modele(self):
        return charger_modele(self.chemin_modele(), self.empreinte)

    def climat(self):
        chemin = self.dossier / "data" / "climat_mensuel.csv"
        if not chemin.exists():
            raise Indisponible("Données climatiques absentes du serveur : prévision impossible pour l'instant.")
        return _climat(str(chemin), chemin.stat().st_mtime)

    # --- Formulaire ------------------------------------------------------------------------------
    def _ligne(self, culture, pcode):
        valeurs = self.lignes.get((culture, pcode))
        if valeurs is None:
            raise Indisponible("Prévision non disponible pour ce gouvernorat : la culture n'y est pas suivie.")
        if not self._complete(valeurs):
            raise Indisponible(
                "Prévision non disponible pour ce gouvernorat : moins de 15 ans de données de récolte."
            )
        return valeurs

    def formulaire(self, culture, gouvernorat):
        valeurs = self._ligne(culture, gouvernorat.pcode)
        champs = []
        if "part_irriguee" in self.variables:
            part = valeurs.get("part_irriguee")
            defaut = (
                "la part irriguée moyenne du gouvernorat est utilisée"
                + ("" if _nan(part) else f" ({part * 100:.0f} % des surfaces, DGEDA 2017)")
            )
            champs.append(Champ(
                nom="irrigue", libelle="Votre champ est-il irrigué ?",
                options=[{"valeur": "oui", "libelle": "Oui"}, {"valeur": "non", "libelle": "Non"}],
                aide=f"Sans réponse, {defaut}.",
            ))
        return champs

    # --- Entrée du modèle ------------------------------------------------------------------------
    def entree(self, culture, gouvernorat, reponses, superficie, annee):
        pcode = gouvernorat.pcode
        valeurs_fixes = dict(self._ligne(culture, pcode))
        hypotheses = []

        irrigue = reponses.get("irrigue") or ""
        if irrigue not in ("", "oui", "non"):
            raise ReponseInvalide({"irrigue": "Répondez oui ou non (ou laissez vide)."})
        if "part_irriguee" in valeurs_fixes:
            if irrigue:
                valeurs_fixes["part_irriguee"] = 1.0 if irrigue == "oui" else 0.0
            elif not _nan(valeurs_fixes["part_irriguee"]):
                hypotheses.append(
                    f"Irrigation : part irriguée moyenne du gouvernorat ({valeurs_fixes['part_irriguee'] * 100:.0f} %)."
                )

        colonnes = list(self.modele().feature_names_in_)
        climat = self.climat()
        ligne_climat = climat.get((pcode, annee))
        if ligne_climat is None:
            raise Indisponible(f"Pas de données climatiques {annee} pour ce gouvernorat.")

        valeurs, normales = {}, {}
        for c in colonnes:
            if c == "culture":
                valeurs[c] = culture
            elif c == "annee":
                valeurs[c] = annee
            elif c in CLIMAT:
                valeurs[c] = CLIMAT[c](ligne_climat)
                passees = [CLIMAT[c](climat[(pcode, a)]) for a in ANNEES_NORMALE if (pcode, a) in climat]
                normales[c] = moyenne(*passees)
            elif c in valeurs_fixes:
                valeurs[c] = NAN if _nan(valeurs_fixes[c]) else valeurs_fixes[c]
            else:
                raise Indisponible(f"Modèle incompatible : variable « {c} » inconnue du serveur.")

        absentes = [LIBELLES.get(c, (c,))[0].lower() for c in colonnes if _nan(valeurs.get(c))]
        if absentes:
            hypotheses.append(
                "Pas encore de données pour : " + ", ".join(absentes)
                + ". Le modèle utilise la valeur habituelle (médiane de son entraînement)."
            )
        contexte = {"oui": "Champ irrigué", "non": "Champ en sec"}.get(irrigue, "Irrigation : moyenne du gouvernorat")
        return Entree(valeurs=valeurs, hypotheses=hypotheses, normales=normales, contexte=contexte)

    def predire(self, culture, entree):
        modele = self.modele()
        return appeler(modele, list(modele.feature_names_in_), entree.valeurs)
