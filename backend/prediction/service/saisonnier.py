"""Modèles régionaux distribués avec leurs prévisions de campagne."""

import json

from referentiels.outils_import import lire_csv, nombre

from .base import Entree, Indisponible, ModelePredictif, appeler, charger_modele


class ModeleSaisonnier(ModelePredictif):
    methode = "Prévision régionale publiée pour la campagne"

    def __init__(self, source):
        super().__init__(source)
        lignes, _ = lire_csv(source)
        self.code = source.stem.removeprefix("predictions_")
        self.version = f"{self.code}_v1"
        dossier = source.parent / "modele"
        self.fichier = dossier / f"modele_{self.version}.joblib"
        self.empreinte = json.loads((dossier / "integrite.json").read_text(encoding="utf-8"))[self.fichier.name]
        self.indice = self.version == "dattes_v1"
        if self.indice:
            self.methode = "Écart régional publié pour les dattes, sans rendement par hectare"
        self.lignes = {
            (l["culture"], l["pcode"]): l for l in lignes
            if l["version_modele"] == self.version and l["culture"] == self.code and l["classe"] != "non_fiable"
        }

    def chemin_modele(self, culture):
        return self.fichier

    def cultures(self):
        return {c for c, _ in self.lignes}

    def gouvernorats(self, culture):
        return sorted(p for c, p in self.lignes if c == culture)

    def formulaire(self, culture, gouvernorat):
        if (culture, gouvernorat.pcode) not in self.lignes:
            raise Indisponible("Ce modèle ne couvre pas ce gouvernorat.")
        return []

    def entree(self, culture, gouvernorat, reponses, superficie, annee):
        self.formulaire(culture, gouvernorat)
        ligne = self.lignes[culture, gouvernorat.pcode]
        if ligne["campagne"] != f"{annee-1}-{annee}":
            raise Indisponible("Prévision indisponible pour cette campagne.")
        valeurs = {"pcode": gouvernorat.pcode}
        if not self.indice:
            valeurs["moyenne_historique"] = nombre(ligne["moyenne_historique_t_ha"])
        return Entree(valeurs, contexte="Prévision régionale publiée")

    def predire(self, culture, entree):
        # Vérification réelle du fichier et du pipeline avec les variables fournies.
        # Les autres valeurs restent manquantes et sont traitées par son imputation intégrée.
        modele = charger_modele(self.fichier, self.empreinte)
        return appeler(modele, list(modele.feature_names_in_), entree.valeurs)
