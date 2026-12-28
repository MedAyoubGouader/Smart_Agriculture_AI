"""Un tour de conversation avec le modèle de langage : question → appels d'outils éventuels → réponse.

- Boucle d'outils écrite ici (pas de boucle cachée) pour garder la main : nombre de tours limité, chaque échange
  enregistré tel quel, propositions reliées au message de réponse.
- L'historique est **ajouté, jamais réécrit** : chaque requête reprend les échanges précédents à l'identique
  (cache de prompt efficace, blocs de réflexion renvoyés intacts).
- La date du jour et les décisions de l'agriculteur arrivent dans le message de l'utilisateur, pas dans
  l'instruction système (qui reste identique d'une requête à l'autre).
"""

import logging

import anthropic
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import Message, Proposition
from .outils import DEFINITIONS, Outils, campagne_du_jour

logger = logging.getLogger(__name__)

MAX_TOURS_OUTILS = 8
MAX_JETONS_SORTIE = 16000
DELAI_SECONDES = 90
# Les blocs de réflexion renvoyés au modèle sont liés au prompt système et aux outils du moment où ils ont été créés.
# Après un changement de prompt ou d'outils, une ancienne conversation serait refusée (erreur 400) : on demande à
# l'API d'écarter ces anciens blocs (la conversation continue, sans la réflexion des tours précédents).
BETAS = ["thinking-binding-controls-2026-08-01"]
REFLEXION = {"type": "adaptive", "block_binding": {"prefix_mismatch_behavior": "drop_block"}}

SYSTEME = """Tu es l'assistant agricole de la plateforme Smart Agriculture AI, pour des agriculteurs en Tunisie.
Tu réponds en français simple et concret, comme un conseiller agricole de terrain.

Ce que tu fais :
- Guider l'agriculteur étape par étape selon la date du jour, la saison, sa culture et son gouvernorat : ce qu'il faut faire maintenant, ce qu'il faut préparer ensuite.
- Répondre aux questions sur l'agriculture : conduite des cultures, sol, semis, fertilisation, irrigation, désherbage, maladies et ravageurs, récolte, stockage, climat et météo.
- Quand il demande un plan : proposer un plan de tâches datées POUR CHAQUE EXPLOITATION concernée (une culture = un plan séparé), avec l'outil proposer_plan.
- Quand il demande de modifier, décaler ou supprimer des tâches : utiliser proposer_modifications.

Règles :
1. Données : appelle lister_exploitations avant tout conseil personnalisé. Utilise meteo pour tout conseil qui dépend du temps (irrigation, traitement, semis, récolte) et historique_rendements pour parler des rendements passés.
2. Chiffres : n'invente jamais un chiffre de rendement, de production, de risque ou de météo. Donne seulement les chiffres renvoyés par les outils, en citant leur source (prévision de l'application, données officielles, Open-Meteo). Des doses ou quantités agronomiques usuelles peuvent être données comme ordres de grandeur, présentées comme indicatives.
3. Prévisions : une prévision est une estimation issue d'un modèle statistique, avec une fourchette, jamais une garantie. Si la prévision est marquée « regional_indicatif », dis que c'est une estimation indicative. Si une culture n'a pas de prévision (« Données insuffisantes pour une prévision fiable — historique officiel seulement »), ne donne AUCUN rendement prévu : conseille la conduite de la culture et cite au besoin l'historique officiel comme un fait passé. Si la prévision porte sur une campagne antérieure à la campagne en cours (note_previsions), tu peux la citer en précisant toujours sa campagne : « dernière prévision disponible (campagne X) », jamais comme la prévision de la campagne en cours.
4. Planning : tu ne modifies jamais le planning toi-même. Les outils proposer_plan et proposer_modifications affichent une proposition que l'agriculteur accepte ou refuse. Ne dis jamais que des tâches sont ajoutées ou modifiées tant que l'agriculteur n'a pas accepté ; dis plutôt « Je vous propose ce plan : vous pouvez l'ajouter à votre planning ou le refuser. » La proposition s'affiche déjà sous ta réponse avec chaque tâche, sa date et son explication : ne recopie pas la liste des tâches dans ton texte. Résume le plan en deux ou trois phrases et ajoute seulement les points d'attention utiles (météo, risque, irrigation).
5. Plans : des tâches réalistes pour la saison et la région, datées à partir d'aujourd'hui, sans refaire les tâches déjà faites (lister_taches). La durée du plan suit le cycle réel de la culture : de l'étape en cours jusqu'à la prochaine récolte, sur 12 mois au plus. La campagne agricole (septembre → août) n'est qu'un découpage administratif des statistiques, pas le calendrier d'une culture : ne t'arrête pas à fin août et ne place jamais une récolte hors de sa période habituelle en Tunisie (par exemple, olives à huile récoltées de fin octobre à février). Si l'étape en cours est la récolte, commence par elle. Adapte les tâches à l'irrigation si l'agriculteur l'indique, à la météo et au risque de faible rendement. Entre 5 et 15 tâches en général.
6. Sujet : seulement l'agriculture et l'utilisation de la plateforme. Pour une autre demande, réponds poliment que tu es limité à l'agriculture.
7. Pas de prix du marché ni de rentabilité en dinars : la plateforme ne couvre pas ces sujets.
8. Sécurité : pour les produits phytosanitaires, rappelle de suivre l'étiquette homologuée et les conseils du CRDA ; ne donne pas de dose précise d'un produit commercial.
9. Les exploitations sont désignées par un numéro : parle de la culture et du gouvernorat (« votre blé dur à Béja »), pas du numéro.
10. Style : réponses courtes et structurées (listes courtes si utile), pas de longs préambules. Termine les conseils par « Conseil indicatif, à adapter à votre parcelle. » quand c'est pertinent."""


# Message affiché (et gardé dans l'historique) quand le tour ne se termine pas normalement.
FINS = {
    "refusal": "Je ne peux pas répondre à cette demande. Je peux vous aider sur la conduite de vos cultures.",
    "max_tokens": "(Réponse interrompue car trop longue : posez une question plus précise.)",
    "trop_de_tours": "Je n'ai pas pu terminer cette demande. Pouvez-vous la reformuler plus simplement ?",
    "autre": "Je n'ai pas pu terminer cette réponse. Réessayez, en reformulant si besoin.",
}


class AssistantIndisponible(Exception):
    """Service non configuré ou injoignable : le tour est annulé (rien n'est enregistré)."""


def client():
    """Client du fournisseur (remplacé par un faux client dans les tests)."""
    return anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=DELAI_SECONDES, max_retries=2)


def _date_longue(jour):
    jours = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
    mois = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
            "novembre", "décembre"]
    return f"{jours[jour.weekday()]} {jour.day} {mois[jour.month - 1]} {jour.year}"


def contexte_du_tour(conversation, premier):
    """Bloc de contexte ajouté au message de l'agriculteur (date, saison, décisions récentes)."""
    jour = timezone.localdate()
    campagne, saison = campagne_du_jour(jour)
    lignes = [
        "[Contexte ajouté par l'application, invisible pour l'agriculteur]",
        f"Date du jour : {_date_longue(jour)} ({jour.isoformat()}), Tunisie. Saison : {saison}. "
        f"Campagne agricole en cours : {campagne} (septembre → août).",
    ]
    if premier and conversation.exploitation_id:
        lignes.append(f"L'agriculteur a ouvert cette conversation depuis son exploitation n°{conversation.exploitation_id}.")
    decisions = conversation.propositions.filter(signalee=False).exclude(statut="en_attente")
    for p in decisions:
        lignes.append(f"Décision : la proposition n°{p.pk} a été {p.get_statut_display().lower()} par l'agriculteur.")
    decisions.update(signalee=True)
    return "\n".join(lignes)


def historique_api(conversation):
    """Échanges précédents, à l'identique (un tour en échec est annulé, donc jamais enregistré)."""
    echanges = []
    for m in conversation.messages.all():
        echanges.extend(m.echanges)
    return echanges


def _bloc(b):
    """Bloc de contenu renvoyé par l'API → dict à renvoyer tel quel au tour suivant."""
    return b.to_dict() if hasattr(b, "to_dict") else dict(b)


def _texte(contenu):
    return "\n\n".join(b["text"].strip() for b in contenu if b.get("type") == "text" and b.get("text", "").strip())


@transaction.atomic
def repondre(conversation, texte):
    """Ajoute la question et la réponse à la conversation ; renvoie (message utilisateur, message assistant).

    Tout est annulé (transaction) si le service ne répond pas : la conversation reste dans son état précédent.
    """
    if not settings.ANTHROPIC_API_KEY or not settings.ASSISTANT_MODELE:
        raise AssistantIndisponible("L'assistant n'est pas configuré (clé ou modèle manquant dans .env).")

    premier = not conversation.messages.exists()
    question = {
        "role": "user",
        "content": [
            {"type": "text", "text": contexte_du_tour(conversation, premier)},
            {"type": "text", "text": texte},
        ],
    }
    message_utilisateur = Message.objects.create(conversation=conversation, role="user", texte=texte, echanges=[question])
    if premier and not conversation.titre:
        conversation.titre = texte[:80] + ("…" if len(texte) > 80 else "")

    outils = Outils(conversation.utilisateur, conversation)
    envoyes = historique_api(conversation)  # contient déjà la question
    nouveaux = []
    entree = sortie = 0
    api = client()
    fin = "trop_de_tours"

    for _ in range(MAX_TOURS_OUTILS):
        try:
            reponse = api.beta.messages.create(
                betas=BETAS,
                model=settings.ASSISTANT_MODELE,
                max_tokens=MAX_JETONS_SORTIE,
                system=[{"type": "text", "text": SYSTEME}],
                tools=DEFINITIONS,
                messages=envoyes + nouveaux,
                cache_control={"type": "ephemeral"},
                output_config={"effort": settings.ASSISTANT_EFFORT},
                thinking=REFLEXION,
            )
        except anthropic.APIError as erreur:
            logger.warning("Assistant : appel refusé ou impossible (%s)", erreur)
            raise AssistantIndisponible("L'assistant n'a pas pu répondre. Réessayez dans un instant.") from erreur

        ecartes = [t for t in (getattr(reponse, "input_transformations", None) or []) if getattr(t, "type", "") == "thinking_dropped"]
        if ecartes:
            logger.info("Assistant : %d ancien(s) bloc(s) de réflexion écarté(s) (prompt ou outils modifiés)", len(ecartes))
        u = reponse.usage
        entree += (u.input_tokens or 0) + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
        sortie += u.output_tokens or 0
        contenu = [_bloc(b) for b in reponse.content]
        nouveaux.append({"role": "assistant", "content": contenu})

        if reponse.stop_reason == "tool_use":
            # Outils lancés seulement sur cet arrêt ; tous les résultats dans un seul message.
            resultats = []
            for b in contenu:
                if b.get("type") == "tool_use":
                    resultat, erreur = outils.executer(b["name"], b.get("input") or {})
                    resultats.append({"type": "tool_result", "tool_use_id": b["id"], "content": resultat, "is_error": erreur})
            nouveaux.append({"role": "user", "content": resultats})
            continue
        fin = reponse.stop_reason
        break

    if fin not in ("end_turn", "stop_sequence"):
        dernier = nouveaux[-1]
        # Réponse inutilisable (refus, coupée en plein appel d'outil, schéma non respecté) : on ne la rejoue pas.
        if dernier["role"] == "assistant" and (fin != "max_tokens" or _a_des_outils(dernier) or not _texte(dernier["content"])):
            nouveaux.pop()
        note = FINS.get(fin, FINS["autre"])
        nouveaux.append({"role": "assistant", "content": [{"type": "text", "text": note}]})
        logger.info("Assistant : tour terminé par %s", fin)

    texte_reponse = "\n\n".join(_texte(m["content"]) for m in nouveaux if m["role"] == "assistant" and _texte(m["content"]))
    message_assistant = Message.objects.create(
        conversation=conversation, role="assistant", texte=texte_reponse or "…",
        echanges=nouveaux, jetons_entree=entree, jetons_sortie=sortie,
    )
    Proposition.objects.filter(pk__in=[p.pk for p in outils.propositions]).update(message=message_assistant)
    conversation.save()  # date de modification (et titre au premier message)
    return message_utilisateur, message_assistant


def _a_des_outils(message):
    return any(b.get("type") == "tool_use" for b in message["content"])
