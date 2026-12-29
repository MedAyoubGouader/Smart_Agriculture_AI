// Chargement des données de l'espace connecté (API Django + GeoJSON statique).
import { useEffect, useState } from 'react'
import api from '../api/client.js'

// Les cultures peuvent être publiées pendant la session.
let contours = null

export function useReferentiels() {
  const [donnees, setDonnees] = useState(null)
  const [erreur, setErreur] = useState(false)
  useEffect(() => {
    let actif = true
    const charger = () => Promise.all([api.get('/referentiels/gouvernorats/'), api.get('/referentiels/cultures/')])
      .then(([g, c]) => {
        if (!actif) return
        setDonnees({ gouvernorats: g.data, cultures: c.data })
        setErreur(false)
      })
      .catch(() => actif && setErreur(true))
    charger()
    window.addEventListener('focus', charger)
    return () => { actif = false; window.removeEventListener('focus', charger) }
  }, [])
  return { referentiels: donnees, erreur }
}

// Requête GET rechargée quand `version` change (après un ajout, une modification, une suppression).
function useLecture(url, version, actualiser = false) {
  const [etat, setEtat] = useState({ donnees: null, erreur: false })
  useEffect(() => {
    if (!url) return undefined
    let actif = true
    const charger = () => api
      .get(url, { timeout: actualiser ? 60000 : 10000 })
      .then(({ data }) => actif && setEtat({ donnees: data, erreur: false }))
      .catch(() => actif && setEtat((e) => ({ ...e, erreur: true })))
    charger()
    if (actualiser) window.addEventListener('focus', charger)
    return () => {
      if (actualiser) window.removeEventListener('focus', charger)
      actif = false
    }
  }, [url, version, actualiser])
  return etat
}

export const useExploitations = (version) => useLecture('/exploitations/', version)
export const useTableauDeBord = (version) => useLecture('/exploitations/tableau-de-bord/', version)

export function enregistrerExploitation(donnees, id) {
  return id ? api.patch(`/exploitations/${id}/`, donnees) : api.post('/exploitations/', donnees)
}
export const supprimerExploitation = (id) => api.delete(`/exploitations/${id}/`)

// --- Administration (routes réservées au rôle admin) ---------------------------------------
export const useTableauDeBordAdmin = (version) => useLecture('/administration/tableau-de-bord/', version)

// filtres = { recherche, role, actif } ; les valeurs vides sont ignorées.
export function useUtilisateurs(filtres, version) {
  const params = new URLSearchParams(Object.entries(filtres).filter(([, v]) => v)).toString()
  return useLecture('/comptes/utilisateurs/' + (params ? '?' + params : ''), version)
}
export const modifierUtilisateur = (id, changements) => api.patch(`/comptes/utilisateurs/${id}/`, changements)
// Scores des modèles importés (MAE, RMSE, R², sigma) et journal du dernier import.
export const useMetriques = (version = 0) => useLecture('/prediction/metriques/', version, true)
export const useOptionsDeploiement = () => useLecture('/prediction/deploiement/', 0, true)
export const deployer = (formulaire) => api.post('/prediction/deploiement/', formulaire, { timeout: 120000 })

// --- Prédiction à la demande (formulaire agriculteur : le serveur interroge le modèle) -------------
// Cultures et gouvernorats où un modèle peut être lancé.
export const useEstimationsPossibles = () => useLecture('/prediction/estimation/', 0, true)
export const chargerFormulaire = (culture, gouvernorat) =>
  api.get('/prediction/estimation/formulaire/', { params: { culture, gouvernorat } })
// Le premier appel charge le modèle en mémoire côté serveur : délai plus long que le reste de l'API.
export const lancerEstimation = (corps) => api.post('/prediction/estimation/', corps, { timeout: 60000 })
export const chargerHistorique = (pcode, culture) => api.get(`/donnees/historique/${pcode}/`, { params: { culture } })
// Estimations du modèle pour les campagnes passées sans chiffre officiel (ex. céréales après 2020).
export const chargerEstimationsPassees = (pcode, culture) =>
  api.get('/prediction/passees/', { params: { culture, pcode } })
// Toutes les prévisions de la campagne à venir pour un gouvernorat (fiche région, page Comparer).
export const usePrevisionsGouvernorat = (pcode) => useLecture(pcode ? `/prediction/gouvernorats/${pcode}/` : null, 0)
// Météo du jour et prévisions à 7 jours d'un gouvernorat (Open-Meteo via le serveur, cache 30 min).
export const useMeteo = (pcode) => useLecture(pcode ? `/meteo/${pcode}/` : null, 0)

// Contours des gouvernorats projetés en SVG (même projection que la maquette : viewBox 0 0 106 226).
export function useContours() {
  const [donnees, setDonnees] = useState(contours)
  useEffect(() => {
    if (contours) return
    fetch('/geo/gouvernorats.geojson')
      .then((r) => r.json())
      .then((g) => {
        const k = 30
        const point = ([x, y]) => ((x - 7.45) * 0.83 * k).toFixed(1) + ',' + ((37.6 - y) * k).toFixed(1)
        const anneau = (a) => 'M' + a.map(point).join('L') + 'Z'
        contours = g.features.map((f) => {
          const polygones = f.geometry.type === 'Polygon' ? [f.geometry.coordinates] : f.geometry.coordinates
          return { pcode: f.properties.pcode, nom: f.properties.nom, d: polygones.map((p) => p.map(anneau).join('')).join('') }
        })
        setDonnees(contours)
      })
      .catch(() => {})
  }, [])
  return donnees
}
