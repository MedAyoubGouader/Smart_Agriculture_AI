/*
 * Prévisions dans l'espace connecté. Elles viennent toutes du backend (fichiers de data/modelling importés) :
 * - chaque exploitation de l'API porte sa prévision (`e.prediction`, production calculée par le serveur) ;
 * - l'aperçu du formulaire lit les prévisions de la carte (même magasin que la carte, carte/donnees.js).
 * Aucune valeur de démonstration.
 */
import { useEffect } from 'react'
import {
  MESSAGE_HISTORIQUE, assurer, campagnePrevision, chargerCatalogue, classeAffichee, culture as infosCulture, pret, prediction,
  predictionNationale, predictionsChargees, useDonnees,
} from '../carte/donnees.js'

export const SEUIL_RISQUE = 25 // % : au-delà, alerte « risque de faible rendement »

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

/** Campagne agricole en cours (septembre → août), ex. « 2026-2027 » le 28 décembre 2026. */
export function campagneDuJour(date = new Date()) {
  const debut = date.getMonth() >= 8 ? date.getFullYear() : date.getFullYear() - 1
  return `${debut}-${debut + 1}`
}

/** Prévisions plus anciennes que la campagne en cours (aucun fichier de prévisions pour celle-ci). */
export const previsionAncienne = (campagne, date = new Date()) =>
  /^\d{4}-\d{4}$/.test(campagne ?? '') && campagne < campagneDuJour(date)

/** « 2025-2026 (dernière disponible) » tant que les prévisions de la campagne en cours n'existent pas. */
export const libellePrevision = (campagne, date = new Date()) =>
  previsionAncienne(campagne, date) ? `${campagne} (dernière disponible)` : (campagne ?? '…')

/** Campagne prévue (lue dans le catalogue des prévisions), ex. « 2025-2026 ». */
export function useCampagne() {
  useDonnees()
  useEffect(() => { chargerCatalogue() }, [])
  return pret() ? campagnePrevision() : '…'
}

function depuisApi(pr) {
  const cls = classeAffichee(pr)
  if (cls === 'na') return { na: true, classe: CLASSES.na, production: null }
  return {
    na: false,
    v: pr.rendement_predit_t_ha,
    lo: pr.borne_basse_t_ha,
    hi: pr.borne_haute_t_ha,
    cls,
    classe: CLASSES[cls],
    risque: pr.proba_faible_rendement == null ? null : Math.round(pr.proba_faible_rendement * 100),
    ecart: pr.ecart_moyenne_pct,
    niveau: pr.niveau,
    nationale: pr.nationale,
    version: pr.version_modele,
  }
}

/** Prévision d'une exploitation renvoyée par l'API (production = rendement prédit × superficie, calculée par le serveur). */
export function predictionExploitation(e) {
  const pr = e.prediction
  if (!pr?.disponible) {
    return { na: true, classe: CLASSES.na, production: null, motif: pr?.motif ?? 'Pas de prévision disponible.' }
  }
  return {
    ...depuisApi(pr),
    campagne: pr.campagne,
    production: pr.production_t == null ? null : { v: pr.production_t, lo: pr.production_basse_t, hi: pr.production_haute_t },
  }
}

/**
 * Aperçu dans le formulaire, avant enregistrement : prévision de la culture pour le gouvernorat (ou valeur nationale).
 * `null` pendant le chargement.
 */
export function useApercu(pcode, code) {
  useDonnees()
  const c = infosCulture(code)
  const avecPrevision = Boolean(c.prevision)
  useEffect(() => {
    chargerCatalogue()
    if (code && avecPrevision) assurer([code], true)
  }, [code, avecPrevision])
  if (!pcode || !code) return null
  if (!pret()) return null
  if (!avecPrevision) return { na: true, motif: MESSAGE_HISTORIQUE, classe: CLASSES.na }
  if (!predictionsChargees(code)) return null
  const pr = prediction(code, pcode) ?? predictionNationale(code)
  if (!pr) return { na: true, motif: 'Pas de prévision pour ce gouvernorat.', classe: CLASSES.na }
  const p = depuisApi(pr)
  return p.na ? { ...p, motif: 'Pas de prévision fiable pour ce gouvernorat.' } : p
}
