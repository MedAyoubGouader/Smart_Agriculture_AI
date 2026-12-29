"""Adaptateurs des publications effectuées depuis l'espace administrateur."""
import math
from pathlib import Path

from django.conf import settings

from .base import Champ, Entree, Indisponible, LIBELLES, ModelePredictif, ReponseInvalide, appeler, charger_modele
from .climat_mensuel import ModeleClimatMensuel

AUTOMATIQUES = {"culture", "pcode", "gouvernorat", "annee", "moyenne_historique"}


class ModeleTableau(ModelePredictif):
    """Régression sur une table de variables numériques, une ligne par gouvernorat."""

    methode = "Modèle régional personnalisé"

    def __init__(self, fichier, publication):
        super().__init__(fichier)
        self.publication = publication
        self.lignes = publication.parametres["lignes"]
        self.variables = publication.parametres["variables"]

    def chemin_modele(self, culture):
        return self.source

    def cultures(self):
        return {self.publication.culture.code}

    def gouvernorats(self, culture):
        return sorted(self.lignes)

    def formulaire(self, culture, gouvernorat):
        if gouvernorat.pcode not in self.lignes:
            raise Indisponible("Ce modèle ne couvre pas ce gouvernorat.")
        valeurs = self.lignes[gouvernorat.pcode]
        champs = []
        for nom in self.variables:
            if nom not in AUTOMATIQUES:
                titre, unite, _ = LIBELLES.get(nom, (nom.replace("_", " ").capitalize(), "", ""))
                champs.append(Champ(nom=nom, libelle=titre, type="nombre", unite=unite,
                                    defaut=valeurs[nom], aide="Valeur régionale proposée, modifiable."))
        return champs

    def entree(self, culture, gouvernorat, reponses, superficie, annee):
        champs = self.formulaire(culture, gouvernorat)
        valeurs = dict(self.lignes[gouvernorat.pcode])
        valeurs.update(culture=culture, pcode=gouvernorat.pcode, gouvernorat=gouvernorat.nom, annee=annee)
        for champ in champs:
            texte = str(reponses.get(champ.nom, "")).strip()
            if texte:
                try:
                    valeur = float(texte.replace(",", "."))
                    if not math.isfinite(valeur):
                        raise ValueError
                except ValueError:
                    raise ReponseInvalide({champ.nom: "Saisissez une valeur numérique valide."})
                valeurs[champ.nom] = valeur
        return Entree(valeurs={nom: valeurs[nom] for nom in self.variables}, contexte="Données régionales")

    def predire(self, culture, entree):
        modele = charger_modele(self.source, self.publication.empreinte)
        return appeler(modele, self.variables, entree.valeurs)


def adaptateur(publication):
    dossier = Path(settings.MODELLING_DIR)
    fichier = dossier / "modele" / "deployes" / publication.fichier
    code = publication.culture.code
    if publication.profil == "cereales":
        modele = ModeleClimatMensuel(dossier / "data/variables_cereales.csv")
        modele.fichier_deploye = fichier
        modele.empreinte = publication.empreinte
        modele.lignes = {cle: v for cle, v in modele.lignes.items() if cle[0] == code}
        return modele
    return ModeleTableau(fichier, publication)
