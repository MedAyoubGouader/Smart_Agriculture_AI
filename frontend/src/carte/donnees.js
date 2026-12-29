/*
 * Données de la carte, lues dans l'API Django (plus aucune valeur inventée) :
 * - catalogue des cultures (public)                     GET /api/prediction/catalogue/
 * - historique officiel d'une culture (public)          GET /api/donnees/series/?culture=
 * - prévisions de la campagne à venir (compte requis)   GET /api/prediction/carte/?culture=
 * - estimations du modèle pour les campagnes passées SANS chiffre officiel (compte requis)
 *                                                       GET /api/prediction/passees/?culture=
 *   Jamais mélangées à l'observé : marquées « estime » et dessinées à part (contour pointillé).
 *
 * Les données sont gardées dans un petit magasin partagé ; `useDonnees()` fait redessiner un composant
 * quand une réponse arrive. Toutes les valeurs sont indexées par le code de gouvernorat (pcode).
 * Aucune culture n'est codée en dur : la liste, les niveaux et les années viennent de l'API.
 */
import { useSyncExternalStore } from 'react'
import api from '../api/client.js'

export const COULEURS = { good: '#3FA66B', mid: '#EE9433', low: '#D64B45' }
export const CLASSES = { good: 'Favorable', mid: 'Intermédiaire', low: 'Faible', na: 'Pas de prédiction fiable' }
const CLASSE_API = { favorable: 'good', intermediaire: 'mid', faible: 'low', non_fiable: 'na' }
// Niveau de prédiction → nombre de barres du badge de fiabilité.
const REL = { regional: 3, regional_indicatif: 2, national: 1, historique: 0 }
export const NIVEAUX = { 3: 'Prévision régionale', 2: 'Prévision régionale indicative', 1: 'Tendance nationale', 0: 'Historique seulement' }
export { MESSAGE_HISTORIQUE } from '../messages.js'
export const INDICATEURS = { yield: 'Rendement prédit', anom: 'Écart à la moyenne', risk: 'Risque de faible rendement', hist: 'Moyenne historique' }
export const NB_ANNEES_FRISE = 25
// Une campagne est « complète » quand au moins cette part des gouvernorats habituels a un chiffre officiel.
export const COUVERTURE_MIN = 0.5
export const MENTION_ESTIMATION = 'Estimation du modèle, pas un chiffre officiel'
export const SEUILS_DEFAUT = { confiance: 0.8, classe_pct: 10, faible: 0.8 }

export const fmt = (v, d) => {
  if (v == null || Number.isNaN(v)) return '—'
  if (d == null) d = Math.abs(v) >= 100 ? 0 : Math.abs(v) >= 10 ? 1 : 2
  return v.toLocaleString('fr-FR', { minimumFractionDigits: d, maximumFractionDigits: d })
}
export const normaliser = (s) => s.normalize('NFD').replace(/[̀-ͯ]/g, '').toLowerCase()
export const signe = (v, d = 0) => (v == null ? '—' : (v >= 0 ? '+' : '−') + fmt(Math.abs(v), d) + ' %')

// ---- Magasin -------------------------------------------------------------------------------------
const etat = { pret: false, erreur: null, codes: [], cultures: {}, campagne: null, historique: {}, predictions: {}, estimations: {} }
const enCours = new Map()
const abonnes = new Set()
let version = 0
const caches = new Map()

function notifier() {
  version++
  caches.clear()
  abonnes.forEach((f) => f())
}
const abonner = (f) => {
  abonnes.add(f)
  return () => abonnes.delete(f)
}
/** Version du magasin : un composant qui l'appelle est redessiné quand des données arrivent. */
export const useDonnees = () => useSyncExternalStore(abonner, () => version)

function memo(cle, calcul) {
  if (!caches.has(cle)) caches.set(cle, calcul())
  return caches.get(cle)
}

function charger(cle, requete, ranger) {
  if (enCours.has(cle)) return enCours.get(cle)
  const promesse = requete()
    .then(({ data }) => ranger(data))
    .catch((e) => {
      etat.erreur = e?.response?.status === 401 ? 'session' : 'reseau'
      enCours.delete(cle) // nouvel essai possible plus tard
    })
    .finally(notifier)
  enCours.set(cle, promesse)
  return promesse
}

export function actualiserCatalogue() {
  enCours.delete('catalogue')
  return chargerCatalogue()
}

export function chargerCatalogue() {
  return charger('catalogue', () => api.get('/prediction/catalogue/', { timeout: 60000 }), (liste) => {
    etat.erreur = null
    etat.cultures = {}
    etat.codes = liste.map((c) => c.code)
    liste.forEach((c) => { etat.cultures[c.code] = { ...c, rel: REL[c.niveau] ?? 0 } })
    etat.campagne = liste.find((c) => c.prevision)?.prevision.campagne ?? null
    etat.pret = true
  })
}

function chargerHistorique(code) {
  return charger('h:' + code, () => api.get('/donnees/series/', { params: { culture: code } }), (d) => {
    const valeurs = {}
    const parAnnee = {}
    d.valeurs.forEach(([p, annee, r, s, prod]) => {
      ;(valeurs[p] ??= {})[annee] = { r, s, p: prod }
      const t = (parAnnee[annee] ??= { prod: 0, sup: 0, somme: 0, n: 0, complet: true })
      t.somme += r
      t.n++
      if (s == null || prod == null) t.complet = false
      else { t.prod += prod; t.sup += s }
    })
    // Rendement national d'une année = production totale / superficie totale des gouvernorats observés,
    // seulement si l'année est complète : avec 2 ou 3 gouvernorats, ce ne serait pas un chiffre national.
    const nMax = Math.max(0, ...Object.values(parAnnee).map((t) => t.n))
    const national = {}
    const couverture = {}
    Object.entries(parAnnee).forEach(([a, t]) => {
      couverture[a] = t.n
      if (t.n >= COUVERTURE_MIN * nMax) national[a] = t.complet && t.sup ? t.prod / t.sup : t.somme / t.n
    })
    // Superficie moyenne officielle de chaque gouvernorat : poids d'une estimation dans le total national.
    const surfaces = {}
    Object.entries(valeurs).forEach(([p, ans]) => {
      const s = Object.values(ans).map((o) => o.s).filter((v) => v != null)
      if (s.length) surfaces[p] = s.reduce((t, v) => t + v, 0) / s.length
    })
    etat.historique[code] = {
      valeurs, moyennes: d.moyennes, national, couverture, surfaces,
      annees: Object.keys(parAnnee).map(Number).sort((a, b) => a - b),
    }
  })
}

function chargerEstimations(code) {
  return charger('e:' + code, () => api.get('/prediction/passees/', { params: { culture: code } }), (d) => {
    const parGouv = {}
    d.valeurs.forEach(([p, annee, r, bb, bh, version]) => { (parGouv[p] ??= {})[annee] = { r, bb, bh, version, estime: true } })
    etat.estimations[code] = parGouv
  })
}

function chargerPredictions(code) {
  return charger('p:' + code, () => api.get('/prediction/carte/', { params: { culture: code } }), (d) => {
    const gouv = {}
    d.gouvernorats.forEach((g) => { gouv[g.pcode] = g })
    etat.predictions[code] = { gouv, nationale: d.nationale, metrique: d.metrique, seuils: d.seuils ?? SEUILS_DEFAUT }
  })
}

/** Charge (une fois) l'historique des cultures demandées, et leurs prévisions si l'utilisateur est connecté. */
export function assurer(codes, prevision) {
  if (!etat.pret) return
  new Set(codes.filter(Boolean)).forEach((code) => {
    const c = etat.cultures[code]
    if (!c) return
    if (c.historique && !etat.historique[code]) chargerHistorique(code)
    if (prevision && c.prevision && !etat.predictions[code]) chargerPredictions(code)
    if (prevision && c.prevision && !etat.estimations[code]) chargerEstimations(code)
  })
}

// ---- Lecture -------------------------------------------------------------------------------------
export const pret = () => etat.pret
export const erreurChargement = () => etat.erreur
export const codesCultures = () => etat.codes
export const culture = (code) => etat.cultures[code] ?? { code, nom: code ?? '—', rel: 0, niveau: 'historique' }
export const campagnePrevision = () => etat.campagne ?? '—'
export const campagne = (y) => (y === 'pred' ? campagnePrevision() : y == null ? '—' : `${y - 1}-${y}`)
export const historiqueCharge = (code) => Boolean(etat.historique[code])
export const predictionsChargees = (code) => Boolean(etat.predictions[code])
export const aHistorique = (code) => Boolean(culture(code).historique)
/** Culture avec une prévision par gouvernorat (régionale ou indicative), donc une carte colorée. */
export const aPrevisionRegionale = (code) => Boolean(culture(code).prevision && culture(code).rel >= 2)
export const estNationale = (code) => Boolean(culture(code).prevision?.nationale && culture(code).rel === 1)
export const estIndicative = (code) => culture(code).rel === 2
/** Culture sans aucune prévision (niveau « historique ») : seulement les valeurs officielles passées. */
export const sansModele = (code) => Boolean(code) && !culture(code).prevision
export const cultureParDefaut = () => etat.codes.find(aPrevisionRegionale) ?? etat.codes[0] ?? null
export const autreCulture = (code, filtre = aPrevisionRegionale) => etat.codes.find((c) => c !== code && filtre(c)) ?? code

export const observe = (code, p, annee) => etat.historique[code]?.valeurs[p]?.[annee]
/** Estimation du modèle pour une campagne passée sans chiffre officiel (comptes seulement), sinon undefined. */
export const estimation = (code, p, annee) => (observe(code, p, annee) ? undefined : etat.estimations[code]?.[p]?.[annee])
/** Observé, ou à défaut l'estimation du modèle (marquée `estime: true`). */
export const observeOuEstime = (code, p, annee) => observe(code, p, annee) ?? estimation(code, p, annee)
export const moyenne = (code, p) => etat.historique[code]?.moyennes[p]
export const prediction = (code, p) => etat.predictions[code]?.gouv[p]
export const predictionNationale = (code) => etat.predictions[code]?.nationale
export const metrique = (code) => etat.predictions[code]?.metrique
export const seuils = (code) => etat.predictions[code]?.seuils ?? SEUILS_DEFAUT
export const classeAffichee = (pr) => (pr?.rendement_predit_t_ha != null || (pr?.version_modele === 'dattes_v1' && pr.ecart_moyenne_pct != null) ? CLASSE_API[pr.classe] ?? 'na' : 'na')

/** Années de la frise : les NB_ANNEES_FRISE dernières, observées ou (connecté) estimées par le modèle. */
export function anneesCulture(code) {
  const a = new Set(etat.historique[code]?.annees ?? [])
  Object.values(etat.estimations[code] ?? {}).forEach((ans) => Object.keys(ans).forEach((y) => a.add(Number(y))))
  return [...a].sort((x, y) => x - y).slice(-NB_ANNEES_FRISE)
}
/** Dernière campagne complète (assez de gouvernorats observés) : campagne montrée par défaut. */
export function derniereAnnee(code) {
  const h = etat.historique[code]
  if (!h) return null
  return [...h.annees].reverse().find((y) => h.national[y] != null) ?? h.annees.at(-1) ?? null
}
/** Nombre de gouvernorats avec un chiffre officiel une année donnée. */
export const couverture = (code, annee) => etat.historique[code]?.couverture[annee] ?? 0
export const serieNationale = (code) => etat.historique[code]?.national ?? {}
/**
 * Valeur nationale des campagnes incomplètes, avec les estimations du modèle là où l'officiel manque
 * (moyenne pondérée par la superficie officielle : réelle si observée, moyenne du gouvernorat sinon).
 * { annee: valeur } ; seulement pour un compte (sans estimations chargées : vide).
 */
export function serieNationaleEstimee(code) {
  return memo('nat-est|' + code, () => {
    const h = etat.historique[code]
    const e = etat.estimations[code]
    const out = {}
    if (!h || !e) return out
    anneesCulture(code).forEach((y) => {
      if (h.national[y] != null) return
      let somme = 0
      let poids = 0
      const ajouter = (r, w) => { if (r != null && w) { somme += r * w; poids += w } }
      Object.keys(h.surfaces).forEach((p) => {
        const o = h.valeurs[p]?.[y]
        if (o) ajouter(o.r, o.s ?? h.surfaces[p])
        else ajouter(e[p]?.[y]?.r, h.surfaces[p])
      })
      if (poids) out[y] = somme / poids
    })
    return out
  })
}
export const seriePcode = (code, p) => etat.historique[code]?.valeurs[p] ?? null
/** Vrai si au moins un gouvernorat n'a qu'une estimation du modèle pour cette campagne passée. */
export const aDesEstimations = (code, annee) =>
  Object.keys(etat.estimations[code] ?? {}).some((p) => estimation(code, p, annee))
/** Estimations du modèle d'un gouvernorat pour les campagnes passées sans chiffre officiel ({ annee: {r, bb, bh} }). */
export const estimationsPcode = (code, p) => etat.estimations[code]?.[p] ?? null

/** Valeur nationale prévue : celle du modèle national, sinon la moyenne des gouvernorats prévus. */
export function previsionNationale(code) {
  const n = predictionNationale(code)
  if (n) return n.rendement_predit_t_ha
  const vals = Object.values(etat.predictions[code]?.gouv ?? {})
    .filter((g) => classeAffichee(g) !== 'na' && g.rendement_predit_t_ha != null).map((g) => g.rendement_predit_t_ha)
  return vals.length ? vals.reduce((t, v) => t + v, 0) / vals.length : null
}

// ---- Valeurs affichées par couche -----------------------------------------------------------------
export const SEQUENTIELLES = {
  rendement: ['Rendement observé', 't/ha', 'sable'],
  superficie: ['Superficie', 'ha', 'sable'],
  production: ['Production', 't', 'sable'],
  ecart: ['Écart à la moyenne observé', '%', 'sable'],
  moyenne: ['Moyenne historique', 't/ha', 'sable'],
}
const RAMPES = { sable: ['#4A4535', '#F1E5C2'] }
export function rampe(k, t) {
  const [a, b] = RAMPES[k].map((h) => [1, 3, 5].map((i) => parseInt(h.substr(i, 2), 16)))
  const u = Math.max(0, Math.min(1, t))
  return 'rgb(' + a.map((v, i) => Math.round(v + (b[i] - v) * u)).join(',') + ')'
}

/** Année réellement affichée par une couche d'historique (en prévision : la dernière campagne observée). */
export const anneeHistorique = (code, annee) => (annee === 'pred' ? derniereAnnee(code) : annee)

/** Couche affichée en dégradé neutre (valeurs observées) plutôt qu'en classes de prévision. */
export const estSequentielle = (l, annee) => l.kind === 'hist' || (l.kind === 'pred' && (annee !== 'pred' || l.ind === 'hist'))

/** Mesure neutre (observée) d'une couche pour un gouvernorat. */
function mesure(l, p, annee) {
  if (l.kind === 'pred' && l.ind === 'hist') return { metric: 'moyenne', v: moyenne(l.crop, p) }
  const y = l.kind === 'hist' ? anneeHistorique(l.crop, annee) : annee
  if (l.kind === 'pred') {
    // Couche de prévision sur une campagne passée : l'officiel, ou à défaut l'estimation du modèle (comptes).
    // Les couches « Historique officiel » (kind 'hist') ne montrent jamais d'estimation.
    const o = observeOuEstime(l.crop, p, y)
    const estime = Boolean(o?.estime)
    if (l.ind === 'anom') {
      const m = moyenne(l.crop, p)
      return { metric: 'ecart', v: o && m ? ((o.r - m) / m) * 100 : null, estime }
    }
    return { metric: 'rendement', v: o?.r, estime }
  }
  const o = observe(l.crop, p, y)
  return { metric: l.metric, v: o ? { rendement: o.r, superficie: o.s, production: o.p }[l.metric] : null }
}

export function valeursSequentielles(l, annee, pcodes) {
  return memo(`seq|${l.kind}|${l.crop}|${l.metric}|${l.ind}|${annee}`, () => {
    const out = {}
    const estimes = new Set()
    let metric = l.metric ?? 'rendement'
    pcodes.forEach((p) => {
      const m = mesure(l, p, annee)
      metric = m.metric
      out[p] = m.v ?? null
      if (m.estime && m.v != null) estimes.add(p)
    })
    const vs = Object.values(out).filter((v) => v != null)
    return { out, estimes, metric, min: vs.length ? Math.min(...vs) : 0, max: vs.length ? Math.max(...vs) : 1 }
  })
}

/** Valeur d'une couche de prévision (campagne à venir), colorée par classe. */
function infoPrevision(l, p) {
  const pr = prediction(l.crop, p)
  const cls = classeAffichee(pr)
  if (cls === 'na') return { na: true, lab: INDICATEURS[l.ind], motif: pr ? 'non_fiable' : 'absente' }
  if (l.ind === 'risk') {
    const r = pr.proba_faible_rendement == null ? null : pr.proba_faible_rendement * 100
    if (r == null) return { na: true, lab: INDICATEURS.risk }
    return { v: r, cls: r < 25 ? 'good' : r <= 50 ? 'mid' : 'low', txt: fmt(r, 0) + ' %', lab: 'Risque de faible rendement' }
  }
  if (l.ind === 'anom' || pr.version_modele === 'dattes_v1') return { v: pr.ecart_moyenne_pct, cls, txt: signe(pr.ecart_moyenne_pct), lab: 'Écart prévu à la moyenne du gouvernorat' }
  return { v: pr.rendement_predit_t_ha, cls, txt: fmt(pr.rendement_predit_t_ha) + ' t/ha', lab: 'Rendement prédit' }
}

/** Ce qu'affiche une couche pour un gouvernorat : valeur, texte, couleur (ou na = gris hachuré). */
export function info(l, p, annee, pcodes) {
  if (l.kind === 'pred' && !estSequentielle(l, annee)) {
    if (!aPrevisionRegionale(l.crop)) return { na: true }
    const i = infoPrevision(l, p)
    if (!i.na) i.color = COULEURS[i.cls]
    return i
  }
  const q = valeursSequentielles(l, annee, pcodes)
  const v = q.out[p]
  if (v == null) return { na: true, lab: SEQUENTIELLES[q.metric][0], neutre: true }
  const [lab, unite, nomRampe] = SEQUENTIELLES[q.metric]
  const min = l.echelle?.min ?? q.min
  const max = l.echelle?.max ?? q.max
  const txt = q.metric === 'ecart' ? signe(v) : fmt(v, unite === 't/ha' ? 2 : 0) + ' ' + unite
  const estime = q.estimes.has(p)
  return {
    v, color: rampe(nomRampe, (v - min) / (max - min || 1)), txt, neutre: true, estime,
    lab: estime ? (q.metric === 'ecart' ? 'Écart estimé à la moyenne' : 'Rendement estimé') : lab,
  }
}

export const aUneCarte = (l) => l.kind === 'admin' || l.kind === 'hist' || (l.kind === 'pred' && aPrevisionRegionale(l.crop))

export function titreCouche(l, annee) {
  const nom = culture(l.crop).nom
  if (l.kind === 'pred') {
    if (l.ind === 'hist') return ['Moyenne historique', nom + ' · rendement moyen observé']
    const prevu = annee === 'pred'
    const estime = !prevu && aDesEstimations(l.crop, annee)
    const t = {
      yield: prevu ? 'Rendement prédit' : estime ? 'Rendement observé ou estimé' : 'Rendement observé',
      anom: prevu ? 'Écart prévu à la moyenne' : estime ? 'Écart à la moyenne (observé ou estimé)' : 'Écart observé à la moyenne',
      risk: 'Risque de faible rendement',
    }[l.ind]
    return [t, nom + ' · ' + campagne(annee)]
  }
  if (l.kind === 'admin') return ['Limites administratives', 'Gouvernorats · 24 unités']
  return [SEQUENTIELLES[l.metric][0], nom + ' · ' + campagne(anneeHistorique(l.crop, annee))]
}

// ---- Catalogue « Explorer les données » (construit depuis l'API) ----------------------------------
const periode = (c) => (c.historique ? `${c.historique.premiere_campagne} → ${c.historique.derniere_campagne}` : 'pas d’historique officiel')

function descriptionPrevision(c) {
  const nom = c.nom.toLowerCase()
  if (c.rel === 1) {
    return `Tendance nationale du rendement de ${nom} : une seule valeur pour toute la Tunisie, les données par gouvernorat ne permettent pas de carte régionale. Les gouvernorats restent en gris, la valeur est donnée dans le panneau.`
  }
  return `Prévision du rendement de ${nom} par gouvernorat pour la campagne ${c.prevision.campagne}, avec un intervalle à 80 %, la probabilité d'un rendement inférieur à 80 % de la moyenne du gouvernorat et l'écart à cette moyenne.` +
    (c.rel === 2 ? ' Estimation indicative : séries courtes et modèle provisoire, à interpréter avec prudence.' : '')
}

export function catalogue() {
  return memo('catalogue', () => {
    const cat = {}
    etat.codes.forEach((code) => {
      const c = etat.cultures[code]
      if (!c.prevision) return
      const relatif = c.prevision.version_modele === 'dattes_v1'
      cat['pred:' + code] = {
        grp: 'pred' + c.rel, titre: (relatif ? 'Écart régional — ' : c.rel === 1 ? 'Tendance nationale — ' : 'Rendement prédit — ') + c.nom, nom: c.nom, rel: c.rel,
        desc: relatif ? 'Écart indicatif par rapport à la moyenne régionale. Aucun rendement à l’hectare disponible.' : descriptionPrevision(c),
        src: `Modèle Smart Agriculture AI (${c.prevision.version_modele})`,
        per: `Historique ${periode(c)} · prévision ${c.prevision.campagne}`,
        res: c.rel === 1 ? 'Nationale' : `Gouvernorat (${c.prevision.nombre_gouvernorats} prévus)`,
        unite: relatif ? '%' : 't/ha', couche: { kind: 'pred', crop: code, ind: relatif ? 'anom' : 'yield' },
      }
    })
    const defaut = etat.codes.find(aHistorique)
    ;[
      ['rendement', 'Rendement observé', 'Rendement officiel par campagne : production / superficie.', 't/ha'],
      ['superficie', 'Superficie', 'Superficie cultivée par gouvernorat, en hectares.', 'ha'],
      ['production', 'Production', 'Production annuelle par gouvernorat, en tonnes.', 't'],
    ].forEach(([k, t, d, u]) => {
      cat['hist:' + k] = {
        grp: 'hist', titre: t, nom: t, desc: d + " La culture se choisit dans l'espace de travail. Couleurs neutres : valeurs observées, pas des prévisions. Les valeurs signalées comme douteuses dans les sources sont exclues.",
        src: 'Statistiques agricoles officielles (DGEDA, CRDA)', per: 'Selon la culture',
        res: 'Gouvernorat (24 unités)', unite: u, couche: { kind: 'hist', metric: k, crop: defaut },
      }
    })
    cat['adm:gouv'] = {
      grp: 'adm', titre: 'Limites des gouvernorats', nom: 'Gouvernorats',
      desc: 'Contours des 24 gouvernorats, utilisés comme unités spatiales de toutes les prédictions régionales.',
      src: 'HDX / OCHA (COD-AB Tunisie), simplifié', per: '—', res: '1:1 000 000 environ', unite: '—', couche: { kind: 'admin' },
    }
    return cat
  })
}

export const cleCatalogue = (l) => (l.kind === 'pred' ? 'pred:' + l.crop : l.kind === 'hist' ? 'hist:' + l.metric : 'adm:gouv')

export function arbre() {
  const cat = catalogue()
  const groupe = (g) => Object.keys(cat).filter((k) => cat[k].grp === g)
  return [
    ['pred', 'Prédictions', [3, 2, 1].map((r) => ['pred' + r, NIVEAUX[r], groupe('pred' + r)]).filter(([, , e]) => e.length)],
    ['hist', 'Historique officiel', groupe('hist')],
    ['adm', 'Limites administratives', ['adm:gouv']],
  ]
}
