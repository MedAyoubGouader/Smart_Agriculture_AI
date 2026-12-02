// Chargement des données de l'espace connecté (API Django + GeoJSON statique).
import { useEffect, useState } from 'react'
import api from '../api/client.js'

// Les référentiels et les contours ne changent pas pendant la session : chargés une seule fois.
let referentiels = null
let contours = null

export function useReferentiels() {
  const [donnees, setDonnees] = useState(referentiels)
  const [erreur, setErreur] = useState(false)
  useEffect(() => {
    if (referentiels) return
    Promise.all([api.get('/referentiels/gouvernorats/'), api.get('/referentiels/cultures/')])
      .then(([g, c]) => {
        referentiels = { gouvernorats: g.data, cultures: c.data }
        setDonnees(referentiels)
      })
      .catch(() => setErreur(true))
  }, [])
  return { referentiels: donnees, erreur }
}

// Requête GET rechargée quand `version` change (après un ajout, une modification, une suppression).
function useLecture(url, version) {
  const [etat, setEtat] = useState({ donnees: null, erreur: false })
  useEffect(() => {
    let actif = true
    api
      .get(url)
      .then(({ data }) => actif && setEtat({ donnees: data, erreur: false }))
      .catch(() => actif && setEtat((e) => ({ ...e, erreur: true })))
    return () => {
      actif = false
    }
  }, [url, version])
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
