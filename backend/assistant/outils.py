"""Outils que le modèle de langage peut appeler.

Lecture seule (exploitations, prévisions, historique, météo, tâches) + deux outils qui **enregistrent une
proposition** sans rien appliquer. Les chiffres donnés au modèle viennent tous de la base et des services de
l'application : il n'a aucun autre accès aux données. Le nom de l'exploitation, le nom et l'email de
l'agriculteur ne lui sont jamais transmis (une exploitation est désignée par son numéro).
"""

import json

from django.utils import timezone

from donnees.models import RendementHistorique
from donnees.views import moyennes_par_gouvernorat
from exploitations.models import Exploitation
from exploitations.serializers import ExploitationSerializer
from meteo.service import MeteoIndisponible, meteo_gouvernorat
from planning.models import Tache
from planning.serializers import TacheProposeeSerializer
from prediction.models import Prediction
from prediction import service
from prediction.selection import campagne_prevision, index_predictions, sigmas
from referentiels.models import Culture, Gouvernorat

from .models import Proposition

TYPES_TACHE = [code for code, _ in Tache.TYPES]
MAX_TACHES_PLAN = 25
MAX_TACHES_LISTE = 60
ANNEES_HISTORIQUE = 12


def estimations_passees(culture, gouvernorat):
    """Estimations du modèle des campagnes passées sans chiffre officiel (même règle que /api/prediction/passees/)."""
    officielles = set(RendementHistorique.objects.filter(culture=culture, gouvernorat=gouvernorat)
                      .values_list("annee", flat=True))
    lignes = (
        Prediction.objects.filter(culture=culture, gouvernorat=gouvernorat, rendement_predit_t_ha__isnull=False)
        .exclude(classe=Prediction.Classe.NON_FIABLE).exclude(campagne__libelle=campagne_prevision())
        .select_related("campagne").order_by("campagne__date_debut")
    )
    return [
        {"annee_recolte": p.campagne.date_fin.year, "rendement_estime_t_ha": round(p.rendement_predit_t_ha, 2),
         "intervalle_t_ha": [round(p.borne_basse_t_ha, 2), round(p.borne_haute_t_ha, 2)]
         if p.borne_basse_t_ha is not None else None}
        for p in lignes if p.campagne.date_fin.year not in officielles
    ]


def _nullable(schema):
    """Champ facultatif en mode strict : tous les champs sont requis, la valeur peut être null."""
    return {**schema, "type": [schema["type"], "null"]}


_TACHE = {
    "type": "object",
    "properties": {
        "titre": {"type": "string", "description": "Action concrète, courte (ex. « Premier apport d'azote au tallage »)."},
        "type": {"type": "string", "enum": TYPES_TACHE},
        "date": {"type": "string", "format": "date", "description": "AAAA-MM-JJ, aujourd'hui ou plus tard."},
        "explication": {"type": "string", "description": "Pourquoi et comment, en une ou deux phrases."},
        "priorite": {"type": "string", "enum": ["haute", "normale"]},
    },
    "required": ["titre", "type", "date", "explication", "priorite"],
    "additionalProperties": False,
}

DEFINITIONS = [
    {
        "name": "lister_exploitations",
        "description": (
            "Liste les exploitations de l'agriculteur : numéro, culture, catégorie, gouvernorat (pcode), délégation, "
            "superficie, niveau de prévision de la culture et prévision de rendement de l'application si elle existe "
            "(sinon le motif). À appeler avant tout conseil personnalisé."
        ),
        "input_schema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False},
    },
    {
        "name": "historique_rendements",
        "description": (
            "Rendements officiels observés (t/ha) d'une culture dans un gouvernorat, dernières années disponibles, "
            "et moyenne officielle. Ce sont des faits passés, jamais une prévision. Pour les campagnes passées sans "
            "chiffre officiel publié, donne à part l'estimation du modèle : à citer comme estimation, jamais comme "
            "un chiffre officiel."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "culture": {"type": "string", "description": "Code de la culture (ex. ble_dur), donné par lister_exploitations."},
                "pcode": {"type": "string", "description": "Code du gouvernorat (ex. TN21)."},
            },
            "required": ["culture", "pcode"],
            "additionalProperties": False,
        },
    },
    {
        "name": "meteo",
        "description": (
            "Météo actuelle et prévisions à 7 jours au centre d'un gouvernorat (pluie, températures, vent, "
            "évapotranspiration ET0) avec les alertes agricoles (gel, chaleur, fortes pluies, vent fort)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"pcode": {"type": "string", "description": "Code du gouvernorat (ex. TN21)."}},
            "required": ["pcode"],
            "additionalProperties": False,
        },
    },
    {
        "name": "lister_taches",
        "description": "Tâches du planning de l'agriculteur (numéro, exploitation, titre, type, date, priorité, faite ou non, origine).",
        "input_schema": {
            "type": "object",
            "properties": {
                "exploitation": _nullable({"type": "integer", "description": "Numéro d'exploitation, ou null pour toutes."}),
                "inclure_faites": {"type": "boolean", "description": "Inclure les tâches déjà faites."},
            },
            "required": ["exploitation", "inclure_faites"],
            "additionalProperties": False,
        },
    },
    {
        "name": "proposer_plan",
        "description": (
            "Propose un plan de tâches datées pour UNE exploitation. Rien n'est ajouté : l'agriculteur voit le plan "
            "avec les boutons « Ajouter au planning » / « Refuser ». Un appel par exploitation (une culture = un plan)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "exploitation": {"type": "integer"},
                "resume": {"type": "string", "description": "Une phrase qui présente le plan."},
                "remplacer": {
                    "type": "boolean",
                    "description": "true pour remplacer les tâches de l'assistant pas encore faites de cette exploitation.",
                },
                "taches": {"type": "array", "items": _TACHE},
            },
            "required": ["exploitation", "resume", "remplacer", "taches"],
            "additionalProperties": False,
        },
    },
    {
        "name": "proposer_modifications",
        "description": (
            "Propose de modifier, décaler, marquer comme faites ou supprimer des tâches existantes (numéros donnés "
            "par lister_taches). Rien n'est appliqué avant l'accord de l'agriculteur. Pour un champ inchangé : null."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "resume": {"type": "string", "description": "Une phrase qui explique les changements."},
                "changements": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "tache": {"type": "integer"},
                            "action": {"type": "string", "enum": ["modifier", "marquer_faite", "supprimer"]},
                            "titre": _nullable({"type": "string"}),
                            "type": {"anyOf": [{"type": "string", "enum": TYPES_TACHE}, {"type": "null"}]},
                            "date": _nullable({"type": "string", "format": "date"}),
                            "priorite": {"anyOf": [{"type": "string", "enum": ["haute", "normale"]}, {"type": "null"}]},
                            "explication": _nullable({"type": "string"}),
                        },
                        "required": ["tache", "action", "titre", "type", "date", "priorite", "explication"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["resume", "changements"],
            "additionalProperties": False,
        },
    },
]
for _d in DEFINITIONS:
    _d["strict"] = True


class ErreurOutil(Exception):
    """Entrée refusée : le message est renvoyé au modèle pour qu'il corrige son appel."""


class Outils:
    """Exécute les outils pour un utilisateur et une conversation (rien ne sort du périmètre de l'utilisateur)."""

    def __init__(self, utilisateur, conversation):
        self.utilisateur = utilisateur
        self.conversation = conversation
        self.propositions = []  # créées pendant ce tour (reliées au message de réponse ensuite)

    def executer(self, nom, entree):
        """Renvoie (texte JSON, erreur ?) pour un bloc tool_result."""
        fonction = getattr(self, "outil_" + nom, None) if nom in {d["name"] for d in DEFINITIONS} else None
        if fonction is None:
            return f"Outil inconnu : {nom}.", True
        try:
            return json.dumps(fonction(**entree), ensure_ascii=False, default=str), False
        except ErreurOutil as e:
            return str(e), True
        except TypeError:
            return "Paramètres invalides pour cet outil.", True

    # ---- Lecture --------------------------------------------------------------------------------------
    def _exploitations(self):
        return Exploitation.objects.filter(proprietaire=self.utilisateur, culture__code__in=service.codes_actifs()).select_related("gouvernorat", "culture__categorie")

    def _exploitation(self, numero):
        e = self._exploitations().filter(pk=numero).first()
        if e is None:
            raise ErreurOutil(f"Exploitation n°{numero} introuvable. Utilisez lister_exploitations.")
        return e

    def outil_lister_exploitations(self):
        contexte = {"predictions": index_predictions(campagne_prevision()), "sigmas": sigmas()}
        exploitations = list(self._exploitations())
        donnees = ExploitationSerializer(exploitations, many=True, context=contexte).data
        resultat = []
        for e, d in zip(exploitations, donnees):
            p = d["prediction"]
            if p and p.get("disponible"):
                prevision = {
                    "campagne": p["campagne"],
                    "rendement_predit_t_ha": p["rendement_predit_t_ha"],
                    "intervalle_80_pct_t_ha": [p["borne_basse_t_ha"], p["borne_haute_t_ha"]],
                    "moyenne_historique_t_ha": p["moyenne_historique_t_ha"],
                    "ecart_a_la_moyenne_pct": p["ecart_moyenne_pct"],
                    "probabilite_faible_rendement": p["proba_faible_rendement"],
                    "classe": p["classe"],
                    "niveau": p["niveau"],
                    "valeur_nationale": p["nationale"],
                    "production_estimee_t": p.get("production_t"),
                }
            else:
                prevision = {"disponible": False, "motif": (p or {}).get("motif")}
            resultat.append({
                "exploitation": e.pk,
                "culture": e.culture.nom,
                "code_culture": e.culture.code,
                "categorie": e.culture.categorie.nom if e.culture.categorie else None,
                "niveau_culture": e.culture.niveau,
                "gouvernorat": e.gouvernorat.nom,
                "pcode": e.gouvernorat.pcode,
                "delegation": e.delegation or None,
                "superficie_ha": float(e.superficie_ha),
                "prevision": prevision,
            })
        if not resultat:
            return {"exploitations": [], "note": "Aucune exploitation enregistrée."}
        return {**etat_campagnes(timezone.localdate(), campagne_prevision()), "exploitations": resultat}

    def outil_historique_rendements(self, culture, pcode):
        culture_obj = Culture.objects.filter(code=culture, code__in=service.codes_actifs()).first()
        gouvernorat = Gouvernorat.objects.filter(pcode=pcode).first()
        if culture_obj is None or gouvernorat is None:
            raise ErreurOutil("Culture ou gouvernorat inconnu (utilisez les codes de lister_exploitations).")
        lignes = RendementHistorique.objects.filter(culture=culture_obj, gouvernorat=gouvernorat).order_by("-annee")
        serie = [
            {"annee_recolte": h.annee, "rendement_t_ha": round(h.rendement_t_ha, 2)}
            for h in lignes[:ANNEES_HISTORIQUE]
        ]
        if not serie:
            return {"culture": culture_obj.nom, "gouvernorat": gouvernorat.nom, "note": "Aucune donnée officielle."}
        moyenne = moyennes_par_gouvernorat(culture_obj, pcode).get(pcode)
        resultat = {
            "culture": culture_obj.nom,
            "gouvernorat": gouvernorat.nom,
            "moyenne_officielle_t_ha": round(moyenne, 2) if moyenne else None,
            "nombre_annees_disponibles": lignes.count(),
            "dernieres_annees": serie,
            "source": "Données officielles (DGEDA, CRDA)",
        }
        if estimees := estimations_passees(culture_obj, gouvernorat):
            resultat["estimations_modele_sans_chiffre_officiel"] = estimees
            resultat["note_estimations"] = (
                "Campagnes passées sans statistique officielle publiée : valeur calculée par le modèle avec le climat "
                "réel. À citer comme « estimation du modèle », jamais comme un rendement observé."
            )
        return resultat

    def outil_meteo(self, pcode):
        gouvernorat = Gouvernorat.objects.filter(pcode=pcode).first()
        if gouvernorat is None:
            raise ErreurOutil("Gouvernorat inconnu.")
        try:
            m = meteo_gouvernorat(pcode)
        except (KeyError, MeteoIndisponible):
            return {"note": "Météo indisponible pour le moment."}
        return {
            "gouvernorat": gouvernorat.nom,
            "actuel": m["actuel"],
            "jours": [
                {k: j[k] for k in ("date", "description", "temp_min_c", "temp_max_c", "pluie_mm", "proba_pluie_pct",
                                   "vent_max_kmh", "rafales_max_kmh", "et0_mm")}
                | {"alertes": [a["message"] for a in j["alertes"]]}
                for j in m["jours"]
            ],
            "source": m["source"],
        }

    def outil_lister_taches(self, exploitation, inclure_faites):
        taches = Tache.objects.filter(exploitation__proprietaire=self.utilisateur, exploitation__culture__code__in=service.codes_actifs())
        if exploitation is not None:
            taches = taches.filter(exploitation=self._exploitation(exploitation))
        if not inclure_faites:
            taches = taches.filter(faite=False)
        total = taches.count()
        liste = [
            {
                "tache": t.pk, "exploitation": t.exploitation_id, "titre": t.titre, "type": t.type,
                "date": t.date.isoformat(), "priorite": t.priorite, "faite": t.faite, "origine": t.source,
            }
            for t in taches.order_by("date", "id")[:MAX_TACHES_LISTE]
        ]
        return {"nombre": total, "taches": liste}

    # ---- Propositions (rien n'est appliqué ici) ---------------------------------------------------------
    def outil_proposer_plan(self, exploitation, resume, remplacer, taches):
        e = self._exploitation(exploitation)
        if not taches:
            raise ErreurOutil("Le plan ne contient aucune tâche.")
        if len(taches) > MAX_TACHES_PLAN:
            raise ErreurOutil(f"Plan trop long : {MAX_TACHES_PLAN} tâches au plus, regroupez les étapes.")
        valides = TacheProposeeSerializer(data=taches, many=True)
        if not valides.is_valid():
            raise ErreurOutil(f"Tâches invalides : {valides.errors}")
        aujourdhui = timezone.localdate()
        if any(t["date"] < aujourdhui for t in valides.validated_data):
            raise ErreurOutil(f"Les dates doivent être aujourd'hui ({aujourdhui.isoformat()}) ou plus tard.")
        contenu = {
            "remplacer": bool(remplacer),
            "taches": [{**t, "date": t["date"].isoformat()} for t in sorted(valides.validated_data, key=lambda t: t["date"])],
        }
        p = Proposition.objects.create(
            conversation=self.conversation, exploitation=e, type="plan", resume=resume[:300], contenu=contenu,
        )
        self.propositions.append(p)
        return {
            "proposition": p.pk,
            "statut": "en_attente",
            "note": "Plan affiché à l'agriculteur avec les boutons « Ajouter au planning » et « Refuser ». "
                    "Rien n'est encore ajouté : ne dites pas que c'est fait.",
        }

    def outil_proposer_modifications(self, resume, changements):
        if not changements:
            raise ErreurOutil("Aucun changement proposé.")
        mes_taches = {t.pk: t for t in Tache.objects.filter(
            exploitation__proprietaire=self.utilisateur, exploitation__culture__code__in=service.codes_actifs(),
            pk__in=[c["tache"] for c in changements]
        )}
        nettoyes = []
        for c in changements:
            tache = mes_taches.get(c["tache"])
            if tache is None:
                raise ErreurOutil(f"Tâche n°{c['tache']} introuvable. Utilisez lister_taches.")
            champs = {k: c[k] for k in ("titre", "type", "date", "priorite", "explication") if c.get(k) is not None}
            if c["action"] == "modifier":
                if not champs:
                    raise ErreurOutil(f"Tâche n°{c['tache']} : aucun champ à modifier.")
                verif = TacheProposeeSerializer(tache, data=champs, partial=True)
                if not verif.is_valid():
                    raise ErreurOutil(f"Tâche n°{c['tache']} : {verif.errors}")
                champs = {k: (v.isoformat() if k == "date" else v) for k, v in verif.validated_data.items()}
            else:
                champs = {}
            nettoyes.append({"tache": tache.pk, "titre_actuel": tache.titre, "action": c["action"], "champs": champs})
        exploitations = {mes_taches[c["tache"]].exploitation for c in nettoyes}
        p = Proposition.objects.create(
            conversation=self.conversation, type="modifications", resume=resume[:300],
            exploitation=exploitations.pop() if len(exploitations) == 1 else None,
            contenu={"changements": nettoyes},
        )
        self.propositions.append(p)
        return {
            "proposition": p.pk,
            "statut": "en_attente",
            "note": "Modifications affichées à l'agriculteur, à accepter ou refuser. Rien n'est encore appliqué.",
        }


def etat_campagnes(jour, campagne_des_previsions):
    """Campagne en cours et campagne des prévisions importées, avec une note si les prévisions sont plus anciennes.

    Les prévisions viennent des fichiers des modèles : tant qu'aucun fichier ne couvre la campagne en cours, la plus
    récente est citée comme « dernière prévision disponible », jamais comme celle de la campagne en cours.
    """
    en_cours, _ = campagne_du_jour(jour)
    etat = {"campagne_en_cours": en_cours, "campagne_des_previsions": campagne_des_previsions}
    if campagne_des_previsions and campagne_des_previsions < en_cours:
        etat["note_previsions"] = (
            f"Les prévisions portent sur la campagne {campagne_des_previsions} : c'est la dernière prévision disponible. "
            f"Aucune prévision n'existe encore pour la campagne en cours ({en_cours})."
        )
    return etat


def campagne_du_jour(jour):
    """Campagne agricole en cours (septembre → août) et saison, pour le contexte donné au modèle."""
    debut = jour.year if jour.month >= 9 else jour.year - 1
    saison = {12: "hiver", 1: "hiver", 2: "hiver", 3: "printemps", 4: "printemps", 5: "printemps",
              6: "été", 7: "été", 8: "été"}.get(jour.month, "automne")
    return f"{debut}-{debut + 1}", saison
