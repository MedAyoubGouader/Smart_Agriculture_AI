"""Publication de modèles validés. Seul un fichier approuvé côté serveur peut être désérialisé."""
import csv
import hashlib
import io
import math
import re
import tempfile
from pathlib import Path

from django.conf import settings
from django.core import serializers as sauvegarde
from django.db import transaction
from django.utils.text import slugify
from rest_framework import serializers

from referentiels.models import Categorie, Culture, Gouvernorat, SaisonAgricole

from . import calculs, service
from .models import Deploiement, MetriqueModele, Prediction
from .selection import campagne_prevision
from .service.base import charger_modele
from .service.publication import AUTOMATIQUES, adaptateur

Erreur = serializers.ValidationError
CEREALES = ("ble_dur", "ble_tendre", "orge")


def dossier():
    return Path(settings.MODELLING_DIR) / "modele/deployes"


class FichiersSerializer(serializers.Serializer):
    profil = serializers.ChoiceField(choices=["cereales", "tableau"])
    modele = serializers.FileField()
    code = serializers.RegexField(r"^[a-z0-9_]{1,40}$", required=False)
    nom = serializers.CharField(max_length=100, required=False)
    categorie = serializers.SlugRelatedField(slug_field="code", queryset=Categorie.objects.all(), required=False)
    version = serializers.RegexField(r"^[a-zA-Z0-9_.-]{1,60}$", required=False)
    zones = serializers.FileField(required=False)
    scores = serializers.FileField(required=False)
    campagne = serializers.RegexField(r"^\d{4}-\d{4}$")
    remplacer = serializers.BooleanField(default=False)

    def validate(self, attrs):
        fichier = attrs["modele"]
        if not fichier.name.lower().endswith(".joblib") or fichier.size > 32 * 1024**2:
            raise Erreur("Choisissez un fichier .joblib de 32 Mo maximum.")
        for cle in ("zones", "scores"):
            f = attrs.get(cle)
            if f and (f.size > 128 * 1024 or not f.name.lower().endswith(".csv")):
                raise Erreur("Les tables doivent être au format CSV, 128 Ko maximum.")
        if attrs["profil"] == "cereales":
            attrs["code"] = "cereales"
        elif "code" not in attrs:
            raise Erreur("Sélectionnez une culture ou saisissez son code.")
        elif attrs["code"] == "cereales":
            raise Erreur("Code réservé au modèle commun des céréales.")
        if attrs["profil"] == "tableau" and not {"version", "zones"} <= attrs.keys():
            raise Erreur("Renseignez la version et les données par gouvernorat.")
        return attrs


def donnees_csv(fichier):
    try:
        texte = fichier.read().decode("utf-8-sig")
        lecteur = csv.DictReader(io.StringIO(texte), delimiter=";" if ";" in texte.splitlines()[0] else ",", strict=True)
        colonnes = lecteur.fieldnames or []
        lignes = list(lecteur)
    except (UnicodeError, csv.Error, IndexError):
        raise Erreur("CSV illisible. Utilisez UTF-8 et des virgules ou points-virgules.")
    if not lignes or len(set(colonnes)) != len(colonnes) or any(None in l or None in l.values() for l in lignes):
        raise Erreur("CSV vide ou colonnes incohérentes.")
    return lignes


def nombre(texte, colonne):
    try:
        valeur = float(texte.strip().replace(",", "."))
        if not math.isfinite(valeur):
            raise ValueError
        return valeur
    except ValueError:
        raise Erreur(f"Valeur numérique invalide dans {colonne}.")


def parametres_tableau(fichier, modele, gouvernorats):
    noms = [str(n) for n in getattr(modele, "feature_names_in_", [])]
    if (not noms or len(noms) > 60 or len(noms) != len(set(noms)) or not callable(getattr(modele, "predict", None))
            or getattr(modele, "_estimator_type", "") == "classifier"
            or any(not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", n) for n in noms)):
        raise Erreur("Utilisez un régresseur avec predict et feature_names_in_ (colonnes nommées).")
    attendues = (set(noms) - AUTOMATIQUES) | {"pcode", "moyenne_historique"}
    lignes = {}
    for ligne in donnees_csv(fichier):
        if set(ligne) != attendues:
            raise Erreur("Colonnes attendues dans le CSV régional : " + ", ".join(sorted(attendues)))
        pcode = ligne.pop("pcode").strip()
        if pcode not in gouvernorats or pcode in lignes:
            raise Erreur(f"Code de gouvernorat inconnu ou répété : {pcode}.")
        valeurs = {k: nombre(v, k) for k, v in ligne.items()}
        if valeurs["moyenne_historique"] <= 0:
            raise Erreur("La moyenne historique doit être strictement positive.")
        lignes[pcode] = valeurs
    return {"variables": noms, "lignes": lignes}


def lire_scores(fichier, culture, version):
    if not fichier:
        return None
    lignes = donnees_csv(fichier)
    ligne = lignes[0]
    champs = {"mae", "rmse", "r2", "ecart_type_erreur", "annees_test"}
    if (len(lignes) != 1 or not champs <= ligne.keys() or ligne.get("culture", culture.code) != culture.code
            or ligne.get("version_modele", version) != version or not 0 < len(ligne["annees_test"]) <= 40):
        raise Erreur("Le CSV des scores doit contenir une ligne pour la culture et la version choisies.")
    valeurs = {k: nombre(ligne[k], k) for k in champs - {"annees_test"}}
    if ligne.get("mae_reference"):
        valeurs["mae_reference"] = nombre(ligne["mae_reference"], "mae_reference")
    if valeurs["r2"] > 1 or any(v < 0 for k, v in valeurs.items() if k != "r2"):
        raise Erreur("Scores invalides. Vérifiez les erreurs et le R².")
    return MetriqueModele(culture=culture, version_modele=version, fichier="espace_admin",
                          annees_test=ligne["annees_test"], **valeurs)


def preparer_culture(d):
    culture = Culture.objects.select_for_update().filter(code=d["code"]).first()
    if culture:
        if d.get("nom") and slugify(d["nom"]) != slugify(culture.nom):
            raise Erreur(f"Ce code est déjà associé à « {culture.nom} ». Vérifiez le nom et le code.")
        if d.get("categorie") and d["categorie"] != culture.categorie:
            raise Erreur(f"La catégorie de cette culture est « {culture.categorie.nom} ».")
        return culture
    if not d.get("nom") or not d.get("categorie") or d["profil"] != "tableau":
        raise Erreur("Renseignez le nom et la catégorie de la nouvelle culture.")
    for code, nom in Culture.objects.values_list("code", "nom"):
        if slugify(nom) == slugify(d["nom"]):
            raise Erreur(f"Cette culture possède déjà le code « {code} ». Utilisez ce code pour la publier.")
    return Culture.objects.create(code=d["code"], nom=d["nom"], categorie=d["categorie"],
                                  niveau=Culture.Niveau.REGIONAL_INDICATIF, ordre=900)


def calculer_carte(publication, modele, campagne, gouvernorats, scores):
    lignes = []
    for pcode, valeurs in publication.parametres["lignes"].items():
        g = gouvernorats[pcode]
        code = publication.culture.code
        entree = modele.entree(code, g, {}, None, campagne.date_fin.year)
        rendement = modele.predire(code, entree)
        moyenne = valeurs["moyenne_historique"]
        sigma = scores.ecart_type_erreur if scores else None
        bas, haut = calculs.fourchette(rendement, sigma) if scores else (None, None)
        lignes.append(Prediction(
            culture=publication.culture, gouvernorat=g, campagne=campagne, rendement_predit_t_ha=rendement,
            moyenne_historique_t_ha=moyenne, classe=calculs.classe(rendement, moyenne),
            ecart_moyenne_pct=calculs.ecart_moyenne(rendement, moyenne),
            proba_faible_rendement=calculs.proba_faible(rendement, moyenne, sigma) if scores else None,
            borne_basse_t_ha=bas, borne_haute_t_ha=haut, niveau=Culture.Niveau.REGIONAL_INDICATIF,
            version_modele=publication.version, fichier="espace_admin",
        ))
    return lignes


def verifier_et_publier(d, fichier, empreinte, auteur):
    if d["campagne"] != campagne_prevision():
        raise Erreur("La campagne a changé. Actualisez la page avant de publier.")
    campagne = SaisonAgricole.objects.get(libelle=d["campagne"])
    gouvernorats = {g.pcode: g for g in Gouvernorat.objects.all()}
    groupe = d["profil"] == "cereales"
    codes = CEREALES if groupe else [d["code"]]
    if (Deploiement.objects.filter(culture__code__in=codes).exists()
            or any(c["culture"] in codes for c in service.interrogeables())):
        raise Erreur("Un modèle est déjà publié pour cette culture. Aucun remplacement effectué.")
    resultat = []
    for code in codes:
        culture = preparer_culture({**d, "code": code})
        existantes = Prediction.objects.filter(culture=culture, campagne=campagne)
        publication = Deploiement(culture=culture, profil=d["profil"], campagne=campagne.libelle,
                                   empreinte=empreinte, fichier=fichier.name, auteur=auteur)
        if groupe:
            score = MetriqueModele.objects.filter(culture=culture, version_modele__startswith="cereales_").first()
            if not score or not existantes.exists():
                raise Erreur("Les références du modèle céréales sont absentes pour cette campagne.")
            publication.version = score.version_modele
        else:
            anciens_scores = MetriqueModele.objects.filter(culture=culture)
            historique = existantes.exists() or anciens_scores.exists()
            if historique and not d["remplacer"]:
                raise Erreur("Il existe des prévisions archivées pour cette culture. Confirmez leur remplacement pour cette campagne.")
            publication.version = d["version"]
            publication.parametres = parametres_tableau(d["zones"], charger_modele(fichier, empreinte), gouvernorats)
            score = lire_scores(d.get("scores"), culture, publication.version)
            lignes = calculer_carte(publication, adaptateur(publication), campagne, gouvernorats, score)
            if historique:
                # Les anciennes valeurs sont conservées avant le changement de version.
                publication.parametres["archive"] = sauvegarde.serialize("json", [*existantes, *anciens_scores])
                existantes.delete()
                anciens_scores.delete()
            if score:
                score.save()
            Prediction.objects.bulk_create(lignes)
            culture.niveau = Culture.Niveau.REGIONAL_INDICATIF
            culture.save(update_fields=["niveau"])
        modele = adaptateur(publication)
        zones = service.verifier_zones(modele, code, campagne.libelle, gouvernorats)
        if not zones or set(zones) != set(modele.gouvernorats(code)):
            raise Erreur(f"Le test a échoué pour {culture.nom}. Vérifiez le modèle et ses variables régionales.")
        if groupe:
            for ligne in existantes.filter(rendement_predit_t_ha__isnull=False).select_related("gouvernorat"):
                entree = modele.entree(code, ligne.gouvernorat, {}, None, campagne.date_fin.year)
                if abs(modele.predire(code, entree) - ligne.rendement_predit_t_ha) > 0.01:
                    raise Erreur(f"Le résultat diffère des prévisions de la version {publication.version}.")
        publication.save()
        resultat.append({"nom": culture.nom, "code": code, "zones": len(zones)})
    return resultat


def publier(d, auteur):
    contenu = d["modele"].read()
    empreinte = hashlib.sha256(contenu).hexdigest()
    destination = dossier()
    # Un .joblib peut exécuter du code, même avant le premier predict. Aucune preuve fournie
    # par la requête n'est acceptée. Le propriétaire du serveur approuve les fichiers localement.
    approuve = destination / "autorisations" / f"{d['code']}-{empreinte}.ok"
    local = Path(settings.MODELLING_DIR) / "a_publier" / f"{d['code']}.joblib"
    if not approuve.is_file() and not (local.is_file() and local.stat().st_size == len(contenu)
                                       and hashlib.sha256(local.read_bytes()).hexdigest() == empreinte):
        raise Erreur(f"Copiez d’abord le fichier de confiance dans data/modelling/a_publier/{local.name} sur le serveur.")
    destination.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=destination, suffix=".joblib", delete=False) as flux:
        fichier = Path(flux.name)
        flux.write(contenu)
    try:
        with transaction.atomic():
            return verifier_et_publier(d, fichier, empreinte, auteur)
    except Exception as exc:
        fichier.unlink(missing_ok=True)
        if isinstance(exc, (service.Indisponible, KeyError, OSError, ValueError, TypeError)):
            raise Erreur("Vérifiez la compatibilité du modèle, ses données et la campagne sélectionnée.") from exc
        raise
