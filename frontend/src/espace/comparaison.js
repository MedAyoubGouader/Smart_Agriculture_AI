/*
 * Calculs de la page « Comparer des cultures » (fonctions pures, testées dans comparaison.test.js).
 *
 * Règle : on ne met jamais face à face les t/ha de deux cultures (tomate ≈ 60 t/ha, blé ≈ 2 t/ha).
 * La comparaison porte sur des indicateurs relatifs : écart à la moyenne du gouvernorat, risque, classe.
 * Dans le graphique, chaque culture est tracée en % de sa propre moyenne (100 = année normale).
 */

import { MESSAGE_HISTORIQUE } from '../messages.js'

export const CLE_CLASSE ={ favorable: 'good', intermediaire: 'mid', faible: 'low', non_fiable: 'na' }
// Écart (en points de %) en dessous duquel deux cultures sont jugées « au coude à coude ».
export const ECART_NEGLIGEABLE = 5

/** Prévision chiffrée et fiable (ni absente, ni « non_fiable »). */
export const previsionUtilisable = (p) => Boolean(p && p.rendement_predit_t_ha != null && p.classe !== 'non_fiable')

/**
 * Série officielle d'un gouvernorat → valeurs et % de la moyenne.
 * `valeurs` = { annee: { r: t/ha, s: ha, p: t } } (magasin de la carte).
 * Unité : le rendement (t/ha) s'il existe, sinon la production (t) — cas d'une culture publiée en production seule.
 */
export function serieRelative(valeurs, moyenneRendement) {
  const annees = Object.keys(valeurs ?? {}).map(Number).sort((a, b) => a - b)
  const avecRendement = annees.some((a) => valeurs[a].r != null)
  const cle = avecRendement ? 'r' : 'p'
  const points = annees.filter((a) => valeurs[a][cle] != null).map((a) => ({ annee: a, valeur: valeurs[a][cle] }))
  let moyenne = avecRendement ? moyenneRendement : null
  if (moyenne == null && points.length) moyenne = points.reduce((t, p) => t + p.valeur, 0) / points.length
  return {
    unite: avecRendement ? 't/ha' : 't',
    moyenne: moyenne ?? null,
    points: points.map((p) => ({ ...p, pct: moyenne ? (p.valeur / moyenne) * 100 : null })),
  }
}

/** Années communes à l'axe du graphique : de la première année observée à la dernière (prévision comprise). */
export function etendueAnnees(series, anneePrevision) {
  const annees = series.flatMap((s) => s.points.map((p) => p.annee))
  if (anneePrevision != null) annees.push(anneePrevision)
  return annees.length ? { debut: Math.min(...annees), fin: Math.max(...annees) } : null
}

/** Prévision exprimée en % de la moyenne du gouvernorat (même base que le modèle), avec sa fourchette. */
export function previsionRelative(p) {
  if (!previsionUtilisable(p) || !p.moyenne_historique_t_ha) return null
  const m = p.moyenne_historique_t_ha
  return {
    pct: (p.rendement_predit_t_ha / m) * 100,
    bas: p.borne_basse_t_ha == null ? null : (p.borne_basse_t_ha / m) * 100,
    haut: p.borne_haute_t_ha == null ? null : (p.borne_haute_t_ha / m) * 100,
  }
}

/**
 * Laquelle s'annonce le mieux cette année ? Compare les écarts à la moyenne (jamais les t/ha).
 * Renvoie 'a', 'b', 'egal' (écart < ECART_NEGLIGEABLE points) ou null (une prévision manque).
 */
export function avantage(pa, pb) {
  if (!previsionUtilisable(pa) || !previsionUtilisable(pb)) return null
  if (pa.ecart_moyenne_pct == null || pb.ecart_moyenne_pct == null) return null
  const d = pa.ecart_moyenne_pct - pb.ecart_moyenne_pct
  if (Math.abs(d) < ECART_NEGLIGEABLE) return 'egal'
  return d > 0 ? 'a' : 'b'
}

const nombre = (v, d = 0) => v.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d })
export const pourcentSigne = (v) => (v == null ? '—' : `${v >= 0 ? '+' : '−'}${nombre(Math.abs(v))} %`)

function tendance(p) {
  const e = pourcentSigne(p.ecart_moyenne_pct)
  if (p.classe === 'favorable') return `au-dessus de sa moyenne (${e})`
  if (p.classe === 'faible') return `en dessous de sa moyenne (${e})`
  return `dans la normale (${e})`
}

// Pourquoi une culture n'a pas de prévision : culture « historique » (pas de modèle) ou gouvernorat non couvert.
function absence(c) {
  if (c.historique) return `${c.nom} : ${MESSAGE_HISTORIQUE.charAt(0).toLowerCase()}${MESSAGE_HISTORIQUE.slice(1)}`
  return `Pas de prévision fiable pour ${c.nom.toLowerCase()} dans ce gouvernorat : seul son historique est affiché.`
}

/**
 * Résumé en une ou deux phrases. a / b = { nom, prevision, historique } (prevision = ligne de l'API ou null ;
 * historique = culture de niveau « historique », sans modèle).
 * Ex. : « À Jendouba en 2025-2026 : orge au-dessus de sa moyenne (+12 %), blé dur dans la normale (+3 %).
 *        Risque de faible rendement : 8 % contre 21 %. »
 */
export function resume({ gouvernorat, campagne, a, b }) {
  const nom = (c) => c.nom.toLowerCase()
  const okA = previsionUtilisable(a.prevision)
  const okB = previsionUtilisable(b.prevision)
  if (!okA && !okB) {
    if (a.historique || b.historique) return `${absence(a)} ${absence(b)}`
    return `Pas de prévision fiable à ${gouvernorat} pour ${nom(a)} ni pour ${nom(b)} : seul leur historique est comparé.`
  }
  if (!okA || !okB) {
    const [avec, sans] = okA ? [a, b] : [b, a]
    return `À ${gouvernorat} en ${campagne}, ${nom(avec)} s'annonce ${tendance(avec.prevision)}. ${absence(sans)}`
  }
  let texte = `À ${gouvernorat} en ${campagne} : ${nom(a)} ${tendance(a.prevision)}, ${nom(b)} ${tendance(b.prevision)}.`
  const ra = a.prevision.proba_faible_rendement
  const rb = b.prevision.proba_faible_rendement
  if (ra != null && rb != null) {
    texte += ` Risque de faible rendement : ${nombre(ra * 100)} % contre ${nombre(rb * 100)} %.`
  }
  return texte
}
