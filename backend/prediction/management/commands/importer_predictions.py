"""
python manage.py importer_predictions [--dossier CHEMIN] [--simulation]

Vide puis recharge les prévisions et les scores des modèles à partir des fichiers de Colab.
Les fichiers sont DÉCOUVERTS dans le dossier (défaut : MODELLING_DIR = data/modelling/) :
- predictions_*.csv : culture, pcode, campagne, rendement_predit_t_ha, borne_basse_t_ha, borne_haute_t_ha,
  moyenne_historique_t_ha, ecart_moyenne_pct, proba_faible_rendement, classe, niveau, version_modele ;
- metriques_*.csv : culture, mae, rmse, r2, mae_reference, ecart_type_erreur, version_modele, annees_test.

Remplacer un modèle = remplacer ses fichiers puis relancer cette commande : aucun code n'est propre à une
culture. Tout est vérifié avant d'écrire, dans une seule transaction : en cas d'erreur, la base est inchangée.
Met aussi à jour le niveau de prédiction de chaque culture (colonne « niveau » des fichiers).
Les fichiers ne sont jamais modifiés.
"""

from collections import defaultdict
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from prediction.models import Deploiement, ImportPredictions, MetriqueModele, Prediction
from referentiels.models import Culture
from referentiels.outils_import import Referentiels, lire_csv, nombre

COLONNES_PREDICTIONS = [
    "culture", "pcode", "campagne", "rendement_predit_t_ha", "borne_basse_t_ha", "borne_haute_t_ha",
    "moyenne_historique_t_ha", "ecart_moyenne_pct", "proba_faible_rendement", "classe", "niveau", "version_modele",
]
COLONNES_METRIQUES = [
    "culture", "mae", "rmse", "r2", "mae_reference", "ecart_type_erreur", "version_modele", "annees_test",
]
NIVEAUX_PREDICTION = {Culture.Niveau.REGIONAL, Culture.Niveau.REGIONAL_INDICATIF, Culture.Niveau.NATIONAL}


def verifier_colonnes(fichier, colonnes, attendues, avertissements):
    manquantes = [c for c in attendues if c not in colonnes]
    if manquantes:
        raise CommandError(f"{fichier.name} : colonne(s) manquante(s) : {', '.join(manquantes)}.")
    en_trop = [c for c in colonnes if c not in attendues]
    if en_trop:
        avertissements.append(f"{fichier.name} : colonne(s) ignorée(s) : {', '.join(en_trop)}.")


def obligatoire(ligne, colonne, ou):
    try:
        valeur = nombre(ligne[colonne])
    except ValueError as erreur:
        raise CommandError(f"{ou} : « {colonne} » n'est pas un nombre ({ligne[colonne]!r}).") from erreur
    if valeur is None:
        raise CommandError(f"{ou} : « {colonne} » est vide.")
    return valeur


def facultatif(ligne, colonne, ou):
    try:
        return nombre(ligne[colonne])
    except ValueError as erreur:
        raise CommandError(f"{ou} : « {colonne} » n'est pas un nombre ({ligne[colonne]!r}).") from erreur


class Command(BaseCommand):
    help = "Vide puis recharge les prévisions et métriques des modèles depuis les fichiers de data/modelling/."

    def add_arguments(self, parser):
        parser.add_argument("--dossier", type=Path, default=settings.MODELLING_DIR,
                            help="Dossier des sorties de Colab (défaut : MODELLING_DIR).")
        parser.add_argument("--simulation", action="store_true",
                            help="Vérifie les fichiers et affiche le bilan sans rien enregistrer.")

    def handle(self, *args, dossier, simulation, **options):
        if not dossier.is_dir():
            raise CommandError(f"Dossier introuvable : {dossier}")
        fichiers_predictions = sorted(dossier.glob("predictions_*.csv"))
        fichiers_metriques = sorted(dossier.glob("metriques_*.csv"))
        if not fichiers_predictions:
            raise CommandError(f"Aucun fichier predictions_*.csv dans {dossier}.")

        with transaction.atomic():
            self.ref = Referentiels()
            self.avertissements = []
            predictions = self.lire_predictions(fichiers_predictions)
            metriques = self.lire_metriques(fichiers_metriques)

            cultures_predites = {p.culture.code for p in predictions}
            for code in sorted(cultures_predites - {m.culture.code for m in metriques}):
                self.avertissements.append(f"{code} : pas de ligne dans les metriques_*.csv (sigma inconnu).")

            # Les publications de l'interface ont leurs propres données et restent en place.
            proteges = set(Deploiement.objects.exclude(profil="cereales").values_list("culture_id", flat=True))
            predictions = [p for p in predictions if p.culture_id not in proteges]
            metriques = [m for m in metriques if m.culture_id not in proteges]
            Prediction.objects.exclude(culture_id__in=proteges).delete()
            MetriqueModele.objects.exclude(culture_id__in=proteges).delete()
            Prediction.objects.bulk_create(predictions, batch_size=1000)
            MetriqueModele.objects.bulk_create(metriques)
            self.mettre_a_jour_niveaux(predictions)
            ImportPredictions.objects.create(
                dossier=str(dossier), fichiers=[f.name for f in fichiers_predictions + fichiers_metriques],
                nombre_predictions=len(predictions), nombre_metriques=len(metriques),
                avertissements=self.avertissements,
            )
            self.bilan(predictions, metriques, len(fichiers_predictions) + len(fichiers_metriques))
            if simulation:
                transaction.set_rollback(True)
                self.stdout.write(self.style.WARNING("Simulation : rien n'a été enregistré."))

    def lire_predictions(self, fichiers):
        objets, vues = [], set()
        classes, niveaux = set(Prediction.Classe.values), set(Prediction.Niveau.values)
        for fichier in fichiers:
            lignes, colonnes = lire_csv(fichier)
            verifier_colonnes(fichier, colonnes, COLONNES_PREDICTIONS, self.avertissements)
            for numero, ligne in enumerate(lignes, start=2):
                ou = f"{fichier.name} ligne {numero}"
                classe, niveau = ligne["classe"].strip(), ligne["niveau"].strip()
                if classe not in classes:
                    raise CommandError(f"{ou} : classe inconnue « {classe} » ({' / '.join(sorted(classes))}).")
                if niveau not in niveaux:
                    raise CommandError(f"{ou} : niveau inconnu « {niveau} » ({' / '.join(sorted(niveaux))}).")
                culture = self.ref.culture(ligne["culture"])
                gouvernorat = self.ref.gouvernorat(ligne["pcode"], ou)
                if (gouvernorat is None) != (niveau == Prediction.Niveau.NATIONAL):
                    self.avertissements.append(f"{ou} : niveau « {niveau} » avec pcode « {ligne['pcode']} ».")
                campagne = self.ref.campagne(ligne["campagne"], ou)
                cle = (culture.code, gouvernorat.pcode if gouvernorat else "", campagne.libelle)
                if cle in vues:
                    raise CommandError(f"{ou} : prévision en double pour {' / '.join(c or 'national' for c in cle)}.")
                vues.add(cle)
                # Sans prévision, seule la classe « non_fiable » est admise (gouvernorat affiché en gris).
                if classe == Prediction.Classe.NON_FIABLE:
                    rendement = facultatif(ligne, "rendement_predit_t_ha", ou)
                else:
                    rendement = obligatoire(ligne, "rendement_predit_t_ha", ou)
                objets.append(Prediction(
                    culture=culture, gouvernorat=gouvernorat, campagne=campagne,
                    rendement_predit_t_ha=None if rendement is None else max(0.0, rendement),
                    borne_basse_t_ha=facultatif(ligne, "borne_basse_t_ha", ou),
                    borne_haute_t_ha=facultatif(ligne, "borne_haute_t_ha", ou),
                    moyenne_historique_t_ha=facultatif(ligne, "moyenne_historique_t_ha", ou),
                    ecart_moyenne_pct=facultatif(ligne, "ecart_moyenne_pct", ou),
                    proba_faible_rendement=facultatif(ligne, "proba_faible_rendement", ou),
                    classe=classe, niveau=niveau, version_modele=ligne["version_modele"].strip(),
                    fichier=fichier.name,
                ))
                # Le lot dattes_v1 mélange des volumes et des indices. Seul l'écart
                # relatif publié a une unité exploitable sur la carte des rendements.
                if objets[-1].version_modele == "dattes_v1" and culture.code == "dattes":
                    p = objets[-1]
                    p.ecart_moyenne_pct = obligatoire(ligne, "ecart_moyenne_pct", ou)
                    p.rendement_predit_t_ha = p.moyenne_historique_t_ha = None
                    p.borne_basse_t_ha = p.borne_haute_t_ha = p.proba_faible_rendement = None
        return objets

    def lire_metriques(self, fichiers):
        objets = {}
        for fichier in fichiers:
            lignes, colonnes = lire_csv(fichier)
            verifier_colonnes(fichier, colonnes, COLONNES_METRIQUES, self.avertissements)
            for numero, ligne in enumerate(lignes, start=2):
                ou = f"{fichier.name} ligne {numero}"
                culture = self.ref.culture(ligne["culture"])
                if culture.code in objets:
                    raise CommandError(f"{ou} : métriques en double pour {culture.code}.")
                objets[culture.code] = MetriqueModele(
                    culture=culture, version_modele=ligne["version_modele"].strip(),
                    mae=obligatoire(ligne, "mae", ou), rmse=obligatoire(ligne, "rmse", ou),
                    r2=obligatoire(ligne, "r2", ou), mae_reference=facultatif(ligne, "mae_reference", ou),
                    ecart_type_erreur=obligatoire(ligne, "ecart_type_erreur", ou),
                    annees_test=ligne["annees_test"].strip(), fichier=fichier.name,
                )
        return list(objets.values())

    def mettre_a_jour_niveaux(self, predictions):
        """Niveau de chaque culture = celui de ses prévisions ; une culture qui n'en a plus passe en historique."""
        niveaux = defaultdict(set)
        for p in predictions:
            niveaux[p.culture.code].add(p.niveau)
        ordre = [Culture.Niveau.REGIONAL, Culture.Niveau.REGIONAL_INDICATIF, Culture.Niveau.NATIONAL]
        for code, trouves in niveaux.items():
            niveau = next(n for n in ordre if n in trouves)
            Culture.objects.filter(code=code).update(niveau=niveau)
        Culture.objects.filter(niveau__in=NIVEAUX_PREDICTION, deploiement=None).exclude(code__in=niveaux).update(
            niveau=Culture.Niveau.HISTORIQUE
        )

    def bilan(self, predictions, metriques, nombre_fichiers):
        sigma = {m.culture.code: m for m in metriques}
        par_culture = defaultdict(list)
        for p in predictions:
            par_culture[p.culture.code].append(p)
        self.stdout.write(f"{nombre_fichiers} fichier(s) lu(s) :")
        for code, liste in sorted(par_culture.items()):
            campagnes = sorted({p.campagne.libelle for p in liste})
            m = sigma.get(code)
            self.stdout.write(
                f"  {code:<16} {len(liste):>4} prévisions · {liste[0].niveau:<18} · {liste[0].version_modele:<24} · "
                f"campagnes {campagnes[0]}→{campagnes[-1]} · "
                + (f"sigma {m.ecart_type_erreur:g}" if m else "pas de métriques")
            )
        for message in self.avertissements:
            self.stdout.write(self.style.WARNING(f"  Attention : {message}"))
        for code in self.ref.cultures_creees:
            self.stdout.write(self.style.WARNING(
                f"  Culture « {code} » créée automatiquement : compléter son nom et sa catégorie dans "
                "data/referentiels/cultures.csv, puis relancer charger_referentiels."
            ))
        self.stdout.write(self.style.SUCCESS(
            f"Import terminé : {len(predictions)} prévisions, {len(metriques)} cultures avec métriques."
        ))
