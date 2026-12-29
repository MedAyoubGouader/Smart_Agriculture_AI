"""
Adaptateur « registre JSON » (aujourd'hui : les 15 modèles d'Ayoub, registre_ayoub.json).

Découverte : chaque fichier `modele/registre_<nom>.json` = {culture: description}. Une description donne
`fichier_modele`, `variables` (colonnes exactes du modèle), `schema_utilisateur` (champs du formulaire) et
`contextes` : un cas par gouvernorat × saison × régime, avec ses entrées prêtes `variables_<année>`.
Le gouvernorat y est écrit en toutes lettres : on le relie au pcode par le nom et les alias du référentiel.
"""

import json
from functools import lru_cache

from .base import Champ, Entree, Indisponible, ModelePredictif, ReponseInvalide, appeler, charger_modele, modalite
from .noms import pcode_par_nom

DENSITE_MAX = 2000  # arbres/ha : au-delà, la saisie est probablement une erreur


@lru_cache(maxsize=4)
def _lire(chemin, date_modification):
    with open(chemin, encoding="utf-8") as f:
        return json.load(f)


def _nombre(texte):
    if texte in (None, ""):
        return None
    try:
        return float(str(texte).replace(" ", "").replace(",", "."))
    except ValueError:
        return False


class ModeleRegistre(ModelePredictif):
    methode = "Modèle régional indicatif (rendements récents et climat de l'année précédente)"

    def __init__(self, source):
        super().__init__(source)  # modele/registre_<nom>.json
        self.dossier = source.parent.parent
        donnees = _lire(str(source), source.stat().st_mtime_ns)
        self.registre = {
            code: d for code, d in donnees.items()
            if isinstance(d, dict) and {"fichier_modele", "variables", "contextes"} <= d.keys()
        }

    def cultures(self):
        return set(self.registre)

    def _contextes(self, culture, pcode=None):
        """[(clé, contexte)] de la culture, éventuellement d'un seul gouvernorat."""
        noms = pcode_par_nom()
        return [
            (cle, ctx) for cle, ctx in self.registre[culture]["contextes"].items()
            if pcode is None or noms.get_pcode(ctx.get("gouvernorat")) == pcode
        ]

    def gouvernorats(self, culture):
        noms = pcode_par_nom()
        return sorted({p for _, ctx in self._contextes(culture) if (p := noms.get_pcode(ctx.get("gouvernorat")))})

    # --- Formulaire ------------------------------------------------------------------------------
    def _cas(self, culture, pcode):
        """Cas observés du gouvernorat {(saison, régime): contexte} et le cas principal (le plus étendu)."""
        contextes = [ctx for _, ctx in self._contextes(culture, pcode)]
        if not contextes:
            raise Indisponible("Pas de modèle pour ce gouvernorat : la culture n'y est pas suivie.")
        cas = {(ctx.get("saison"), ctx.get("regime")): ctx for ctx in contextes}
        principal = max(contextes, key=lambda c: c.get("superficie_ref_ha") or 0)
        return cas, (principal.get("saison"), principal.get("regime"))

    def _regimes(self, culture):
        """Régimes proposés : ceux du formulaire prévu par le modèle (schema_utilisateur), sinon ceux observés."""
        d = self.registre[culture]
        prevus = d.get("schema_utilisateur", {}).get("options_regime")
        return prevus or sorted({c.get("regime") for c in d["contextes"].values() if c.get("regime")})

    def _schema(self, culture):
        return self.registre[culture].get("schema_utilisateur", {})

    def _avec_arbres(self, culture):
        d = self.registre[culture]
        return "densite_arbres_ha" in d["variables"] and "nombre_arbres" in self._schema(culture).get("champs", [])

    def taux_huile(self, culture):
        """% d'huile extraite des olives (registre : schema_utilisateur.taux_huile_pct), ou None."""
        return self._schema(culture).get("taux_huile_pct")

    def formulaire(self, culture, gouvernorat):
        cas, (saison0, regime0) = self._cas(culture, gouvernorat.pcode)
        champs = []
        saisons = sorted({s for s, _ in cas if s})
        if len(saisons) > 1:
            champs.append(Champ(
                nom="saison", libelle="Saison", facultatif=False, defaut=saison0,
                options=[{"valeur": s, "libelle": modalite(s)} for s in saisons],
                aide="Saisons suivies par les statistiques officielles de ce gouvernorat.",
            ))
        observes = sorted({modalite(r) for _, r in cas if r})
        champs.append(Champ(
            nom="regime", libelle="Régime hydrique", facultatif=False, defaut=regime0,
            options=[{"valeur": r, "libelle": modalite(r)} for r in self._regimes(culture)],
            aide=f"Cas suivis dans ce gouvernorat : {', '.join(observes)}. Les autres choix sont estimés à partir de ces cas.",
        ))
        if self._avec_arbres(culture):
            champs.append(Champ(
                nom="nombre_arbres", libelle="Nombre d'arbres", type="nombre", unite="arbres",
                aide="Sert à calculer la densité de plantation (avec la superficie). "
                "Sans réponse, la densité habituelle est utilisée.",
            ))
        return champs

    # --- Entrée du modèle ------------------------------------------------------------------------
    def entree(self, culture, gouvernorat, reponses, superficie, annee):
        cas, (saison0, regime0) = self._cas(culture, gouvernorat.pcode)
        saison = reponses.get("saison") or saison0
        regime = reponses.get("regime") or regime0
        if saison not in {s for s, _ in cas}:
            raise ReponseInvalide({"saison": "Saison non suivie dans ce gouvernorat."})
        if regime not in self._regimes(culture) and (saison, regime) not in cas:
            raise ReponseInvalide({"regime": "Régime inconnu pour cette culture."})

        hypotheses = []
        ctx = cas.get((saison, regime))
        if ctx is None:
            # Cas non suivi séparément (ex. « irrigué » à Sfax, où les statistiques mélangent irrigué et pluvial) :
            # on part du cas de la même saison, de préférence « tous régimes », et on change le régime.
            meme_saison = [c for (s, _), c in cas.items() if s == saison]
            ctx = next((c for c in meme_saison if c.get("regime") == "tous_regimes"), None) or max(
                meme_saison, key=lambda c: c.get("superficie_ref_ha") or 0
            )
            hypotheses.append(
                f"Le cas « {modalite(regime)} » n'est pas suivi séparément dans ce gouvernorat : estimation construite "
                f"à partir des rendements « {modalite(ctx.get('regime'))} » (extrapolation, à prendre avec prudence)."
            )
        pretes = ctx.get(f"variables_{annee}")
        if not pretes:
            raise Indisponible(f"Le modèle n'a pas d'entrées pour la campagne {annee - 1}-{annee}.")
        valeurs = dict(pretes)
        if "regime" in valeurs:
            valeurs["regime"] = regime
        if ctx.get("regime") != regime and "densite_arbres_ha" in valeurs:
            # Densité habituelle du régime choisi (schema_utilisateur.densite_defaut_ha), si le registre la donne.
            valeurs["densite_arbres_ha"] = (self._schema(culture).get("densite_defaut_ha") or {}).get(
                regime, valeurs["densite_arbres_ha"]
            )

        if self._avec_arbres(culture):
            arbres = _nombre(reponses.get("nombre_arbres"))
            if arbres is False or (arbres is not None and arbres <= 0):
                raise ReponseInvalide({"nombre_arbres": "Nombre d'arbres supérieur à 0."})
            if arbres:
                if not superficie:
                    raise ReponseInvalide({"nombre_arbres": "Indiquez aussi la superficie pour calculer la densité."})
                densite = arbres / float(superficie)
                if densite > DENSITE_MAX:
                    raise ReponseInvalide({"nombre_arbres": f"Densité de {densite:.0f} arbres/ha : vérifiez la saisie."})
                valeurs["densite_arbres_ha"] = round(densite, 1)
            elif valeurs.get("densite_arbres_ha") is not None:
                hypotheses.append(f"Densité de plantation habituelle : {valeurs['densite_arbres_ha']:.0f} arbres/ha.")

        if ctx.get("nb_annees_recalees"):
            fin = ctx.get("derniere_annee_serie") or annee - 1
            debut = (ctx.get("derniere_annee_officielle") or fin - 1) + 1
            periode = f"en {fin}" if debut >= fin else f"de {debut} à {fin}"
            hypotheses.append(
                f"Pas de chiffres officiels publiés {periode} : les rendements récents utilisés par le "
                "modèle sont eux-mêmes estimés. Estimation indicative."
            )
        saisons = {s for s, _ in cas if s}
        libelle = " · ".join(([modalite(saison)] if len(saisons) > 1 else []) + [modalite(regime)])
        return Entree(valeurs=valeurs, hypotheses=hypotheses, contexte=libelle)

    def chemin_modele(self, culture):
        return self.dossier / self.registre[culture]["fichier_modele"]

    def predire(self, culture, entree):
        d = self.registre[culture]
        modele = charger_modele(self.chemin_modele(culture), d.get("sha256_modele"))
        return appeler(modele, list(d["variables"]), entree.valeurs)
