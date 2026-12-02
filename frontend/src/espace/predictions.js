/*
 * Prédiction d'une exploitation (gouvernorat × culture) pour la campagne en prévision.
 *
 * PROVISOIRE : on lit les valeurs de démonstration de la carte (donneesDemo.js).
 * Quand le modèle sera prêt, predictions.csv sera importé dans Django et seule cette fonction
 * changera (appel à l'API des prédictions) : les écrans qui l'utilisent restent identiques.
 */
import { CULTURES, PREVISION, base, classe, risque } from '../carte/donneesDemo.js'

export const DEMONSTRATION = true
export const CAMPAGNE = PREVISION.libelle // 2025-2026
export const SEUIL_RISQUE = 25 // % : au-delà, alerte « risque de faible rendement »

// Code de culture de la base (= code de predictions.csv) → clé des données de démonstration.
const DEMO = {
  ble_dur: 'ble', ble_tendre: 'bt', orge: 'orge', olivier: 'olive', agrumes: 'agr', tomate: 'tom',
  pomme_de_terre_saison: 'pdt', pomme_de_terre_arriere_saison: 'pdt', dattes: 'dat',
}

/**
 * @returns {{na: true, raison: 'culture'|'gouvernorat'} |
 *           {na: false, v: number, lo: number, hi: number, cls: 'good'|'mid'|'low', risque: number}}
 *   v, lo, hi en t/ha (intervalle de prévision à 80 %) ; risque = probabilité de faible rendement en %.
 */
export function predictionPour(pcode, culture) {
  const cle = DEMO[culture]
  if (!cle || CULTURES[cle].rel === 1) return { na: true, raison: 'culture' }
  const v = base(cle, pcode)
  if (v == null) return { na: true, raison: 'gouvernorat' }
  const largeur = CULTURES[cle].rel === 3 ? 0.16 : 0.24 // séries plus courtes → intervalle plus large
  return { na: false, v, lo: v * (1 - largeur), hi: v * (1 + largeur), cls: classe(v, CULTURES[cle].th), risque: risque(cle, pcode) }
}

// Message quand il n'y a pas de prédiction fiable, selon le niveau de la culture.
export function motifSansPrediction(prediction, niveau) {
  if (prediction.raison === 'gouvernorat') return 'Culture peu présente ou séries insuffisantes dans ce gouvernorat.'
  if (niveau === 'historique') return 'Séries trop courtes : historique seulement, pas de prévision.'
  return 'Pas de prévision régionale : tendance nationale seulement.'
}

// Prédiction d'une exploitation de l'API, avec la production estimée (rendement × superficie).
export function predictionExploitation(e) {
  const p = predictionPour(e.gouvernorat, e.culture)
  const s = e.superficie_ha
  return {
    ...p,
    classe: CLASSES[p.na ? 'na' : p.cls],
    production: p.na ? null : { v: p.v * s, lo: p.lo * s, hi: p.hi * s },
  }
}

export const CLASSES = {
  good: { libelle: 'Favorable', fg: '#1F6B43', bg: 'rgba(46,143,91,.13)', point: '#2E8F5B', sombre: '#3FA66B', sombreFg: '#0F1510' },
  mid: { libelle: 'Intermédiaire', fg: '#9A5512', bg: 'rgba(217,131,36,.15)', point: '#D98324', sombre: '#EE9433', sombreFg: '#0F1510' },
  low: { libelle: 'Faible', fg: '#962F2A', bg: 'rgba(200,70,63,.13)', point: '#C8463F', sombre: '#D64B45', sombreFg: '#fff' },
  na: { libelle: 'Non fiable', fg: '#5E655E', bg: 'repeating-linear-gradient(45deg,#E7E6E0 0 3px,#F3F2ED 3px 6px)', point: '#9AA09A', sombre: '#6A706A', sombreFg: '#fff' },
}

export const NIVEAUX = {
  regional: 'Prévision régionale',
  regional_indicatif: 'Prévision indicative',
  national: 'Tendance nationale',
  historique: 'Historique seulement',
}
