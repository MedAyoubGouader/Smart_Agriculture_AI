/*
 * Assistant agricole — couche de données et fonctions pures.
 *
 * Le modèle de langage est interrogé par le serveur (app Django `assistant`) : le navigateur ne voit jamais la clé.
 *   listerConversations   → GET    /api/assistant/conversations/
 *   creerConversation     → POST   /api/assistant/conversations/            (exploitation de départ facultative)
 *   chargerConversation   → GET    /api/assistant/conversations/<id>/       (messages + propositions)
 *   supprimerConversation → DELETE /api/assistant/conversations/<id>/
 *   envoyerQuestion       → POST   /api/assistant/conversations/<id>/messages/
 *   deciderProposition    → POST   /api/assistant/propositions/<id>/(accepter|refuser)/
 * L'assistant ne modifie jamais le planning : il crée des propositions, que l'agriculteur accepte ou refuse.
 */
import api from '../api/client.js'

// Une réponse peut demander plusieurs consultations (exploitations, météo, historique…) : délai large.
const DELAI_REPONSE_MS = 180000
export const LONGUEUR_MAX_QUESTION = 2000

export const listerConversations = async () => (await api.get('/assistant/conversations/')).data
export const chargerConversation = async (id) => (await api.get(`/assistant/conversations/${id}/`)).data
export const supprimerConversation = (id) => api.delete(`/assistant/conversations/${id}/`)

export async function creerConversation(exploitation = null) {
  return (await api.post('/assistant/conversations/', { exploitation })).data
}

/** Renvoie { titre, messages: [question, réponse] } ; erreur 503 si le service ne répond pas. */
export async function envoyerQuestion(id, texte) {
  return (await api.post(`/assistant/conversations/${id}/messages/`, { texte }, { timeout: DELAI_REPONSE_MS })).data
}

/** `retenues` : indices des lignes gardées (toutes si absent). Renvoie la proposition mise à jour. */
export async function deciderProposition(id, decision, retenues) {
  const corps = decision === 'accepter' && retenues ? { retenues: [...retenues].sort((a, b) => a - b) } : {}
  return (await api.post(`/assistant/propositions/${id}/${decision}/`, corps)).data
}

/** Message d'erreur lisible pour une question qui n'a pas abouti. */
export function messageErreur(erreur) {
  const r = erreur?.response
  if (!r) return erreur?.code === 'ECONNABORTED' ? "L'assistant a mis trop de temps à répondre. Réessayez." : 'Serveur injoignable. Vérifiez votre connexion.'
  const d = r.data
  return d?.detail || d?.texte?.[0] || "L'assistant n'a pas pu répondre. Réessayez dans un instant."
}

// ---- Texte des réponses -----------------------------------------------------------------------
/*
 * Les réponses utilisent une mise en forme légère (paragraphes, listes, **gras**, titres « ## »).
 * On la transforme en blocs simples, affichés par React : jamais de HTML injecté.
 */
function segments(ligne) {
  return ligne.split(/(\*\*[^*]+\*\*)/).filter(Boolean).map((s) =>
    s.startsWith('**') && s.endsWith('**') && s.length > 4 ? { gras: true, texte: s.slice(2, -2) } : { gras: false, texte: s })
}

export function analyserTexte(texte) {
  const blocs = []
  let paragraphe = []
  const fermer = () => {
    if (paragraphe.length) blocs.push({ type: 'p', lignes: paragraphe.map(segments) })
    paragraphe = []
  }
  for (const brute of (texte ?? '').split('\n')) {
    const ligne = brute.trim()
    const puce = ligne.match(/^[-*•]\s+(.*)$/)
    const numero = ligne.match(/^(\d+)[.)]\s+(.*)$/)
    const titre = ligne.match(/^#{1,4}\s+(.*)$/)
    if (!ligne) {
      fermer()
    } else if (puce || numero) {
      fermer()
      const type = puce ? 'ul' : 'ol'
      const element = segments(puce ? puce[1] : numero[2])
      const dernier = blocs[blocs.length - 1]
      if (dernier?.type === type) dernier.elements.push(element)
      else blocs.push({ type, elements: [element] })
    } else if (titre) {
      fermer()
      blocs.push({ type: 'titre', lignes: [segments(titre[1].replace(/\*\*/g, ''))] })
    } else if (/^-{3,}$/.test(ligne)) {
      fermer()
    } else {
      paragraphe.push(ligne)
    }
  }
  fermer()
  return blocs
}

// ---- Historique -------------------------------------------------------------------------------
const debutJour = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate())

/** Conversations groupées par ancienneté (dernière activité), dans l'ordre reçu (la plus récente d'abord). */
export function regrouperConversations(liste, maintenant = new Date()) {
  const aujourdhui = debutJour(maintenant)
  const semaine = new Date(aujourdhui)
  semaine.setDate(aujourdhui.getDate() - 7)
  const groupes = [["Aujourd'hui", []], ['7 derniers jours', []], ['Plus ancien', []]]
  for (const c of liste) {
    const d = new Date(c.date_modification)
    groupes[d >= aujourdhui ? 0 : d >= semaine ? 1 : 2][1].push(c)
  }
  return groupes.filter(([, l]) => l.length)
}

// ---- Questions préparées ----------------------------------------------------------------------
const lieu = (e) => `mon ${e.culture_nom.toLowerCase()} à ${e.gouvernorat_nom}`

/** Question envoyée depuis le Planning (« Générer un plan ») : la culture et le lieu suffisent, le serveur fournit le reste. */
export function questionPlan(exploitation = null) {
  if (!exploitation) {
    return "Propose-moi un plan de travaux pour chacune de mes exploitations (un plan par culture), d'aujourd'hui jusqu'à la fin de la campagne. "
      + "Tiens compte de la météo des prochains jours, de la prévision de rendement et des tâches déjà dans mon planning. "
      + 'Mes champs sont … (irrigués / en sec) ; précisions éventuelles : …'
  }
  return `Propose-moi un plan de travaux pour ${lieu(exploitation)}, d'aujourd'hui jusqu'à la fin de la campagne. `
    + "Tiens compte de la météo des prochains jours, de la prévision de rendement et des tâches déjà dans mon planning. "
    + 'Mon champ est … (irrigué / en sec) ; '
    + 'précisions éventuelles : …'
}

/** Suggestions affichées dans une conversation vide, selon l'exploitation choisie (ou la première). */
export function suggestions(exploitations, exploitationId = null) {
  const e = exploitations.find((x) => x.id === exploitationId) ?? exploitations[0]
  if (!e) {
    return [
      'Quelles cultures sont suivies par la plateforme, et lesquelles ont une prévision ?',
      'Quels travaux sont importants en ce moment pour les céréales en Tunisie ?',
      "Comment protéger un verger du gel de fin d'hiver ?",
    ]
  }
  return [
    `Que dois-je faire cette semaine pour ${lieu(e)} ?`,
    `Propose-moi un plan de travaux pour ${lieu(e)} jusqu'à la récolte.`,
    `La météo des prochains jours à ${e.gouvernorat_nom} permet-elle de traiter ou d'irriguer ?`,
    `Comment se situe la prévision de ${lieu(e)} par rapport aux années passées ?`,
  ]
}

// ---- Propositions -----------------------------------------------------------------------------
export const ACTIONS = { modifier: 'Modifier', marquer_faite: 'Marquer comme faite', supprimer: 'Supprimer' }
export const LIBELLES_CHAMPS = { titre: 'titre', type: 'type', date: 'date', priorite: 'priorité', explication: 'explication' }

/** Lignes d'une proposition (tâches d'un plan ou changements), quel que soit son type. */
export const lignesProposition = (p) => (p.type === 'plan' ? p.contenu?.taches : p.contenu?.changements) ?? []

/** Indices retenus après décision (toutes les lignes si l'agriculteur a tout accepté). */
export function lignesRetenues(p) {
  if (p.statut !== 'acceptee') return new Set()
  const r = p.contenu?.retenues
  return new Set(r ?? lignesProposition(p).map((_, i) => i))
}
