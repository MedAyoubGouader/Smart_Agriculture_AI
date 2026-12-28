/*
 * Planning des tâches — couche de données.
 *
 * Les tâches sont enregistrées en base (app Django `planning`) :
 *   chargerTaches        → GET    /api/planning/taches/
 *   enregistrerTache     → POST   /api/planning/taches/          (PATCH /api/planning/taches/<id>/)
 *   supprimerTache       → DELETE /api/planning/taches/<id>/
 *   ajouterPlan          → POST   /api/planning/plans/           (plusieurs tâches, remplacement facultatif)
 * Les plans proposés viennent de l'assistant agricole (assistant.js) : ils sont ajoutés par le serveur quand
 * l'agriculteur les accepte. Les pages n'appellent rien d'autre que ce fichier pour les tâches.
 */
import { useCallback, useEffect, useState } from 'react'
import api from '../api/client.js'

// Types de tâches (même liste que celle qui sera demandée à l'assistant). `d` = tracé de l'icône.
export const TYPES = {
  preparation: { libelle: 'Préparation du sol', d: 'M4 18h16M6 18l3-8h6l3 8M9 10V6h6v4' },
  semis: { libelle: 'Semis / plantation', d: 'M12 21v-9M12 12C12 8 9 5 4 5c0 4 3 7 8 7zM12 14c0-4 3-6 8-6 0 4-3 6-8 6z' },
  fertilisation: { libelle: 'Fertilisation', d: 'M7 3h10l-1 5H8zM8 8l-2 13h12L16 8M10 13h4' },
  irrigation: { libelle: 'Irrigation', d: 'M12 3.5s6 6.6 6 10.5a6 6 0 01-12 0c0-3.9 6-10.5 6-10.5z' },
  desherbage: { libelle: 'Désherbage', d: 'M5 20l7-7M12 13c0-4 2-7 6-8 0 4-2 7-6 8zM12 13c-1-3-3-5-7-5 0 3 3 5 7 5z' },
  traitement: { libelle: 'Traitement / protection', d: 'M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4' },
  taille: { libelle: 'Taille', d: 'M6 6a2.5 2.5 0 1 0 0 .01M6 18a2.5 2.5 0 1 0 0 .01M8 7.5L20 18M8 16.5L20 6' },
  observation: { libelle: 'Observation', d: 'M2 12s3.5-6 10-6 10 6 10 6-3.5 6-10 6S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z' },
  recolte: { libelle: 'Récolte', d: 'M4 20h16M6 20l2-9h8l2 9M9 11V7a3 3 0 0 1 6 0v4' },
  autre: { libelle: 'Autre', d: 'M5 12h.01M12 12h.01M19 12h.01' },
}
export const PRIORITES = { haute: 'Prioritaire', normale: 'Normale' }

// ---- API ---------------------------------------------------------------------------------------
const CHAMPS = ['exploitation', 'titre', 'type', 'date', 'explication', 'priorite', 'faite']

export async function chargerTaches() {
  return (await api.get('/planning/taches/')).data
}

export async function enregistrerTache(tache) {
  const corps = Object.fromEntries(CHAMPS.filter((c) => tache[c] !== undefined).map((c) => [c, tache[c]]))
  const { data } = tache.id ? await api.patch(`/planning/taches/${tache.id}/`, corps) : await api.post('/planning/taches/', corps)
  return data
}

export const supprimerTache = (id) => api.delete(`/planning/taches/${id}/`)

/** Ajoute les tâches retenues ; `remplacer` retire d'abord les tâches de l'assistant non faites de l'exploitation. */
export async function ajouterPlan(exploitation, taches, remplacer) {
  const liste = taches.map(({ titre, type, date, explication, priorite }) => ({ titre, type, date, explication: explication ?? '', priorite }))
  return (await api.post('/planning/plans/', { exploitation, taches: liste, remplacer: Boolean(remplacer) })).data
}

const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const aujourdhuiIso = () => iso(new Date())

// ---- Regroupement par période ------------------------------------------------------------------
/** 'retard' | 'semaine' (7 prochains jours) | 'mois' (30 jours) | 'plus_tard' | 'faite' */
export function periode(tache, aujourdhui = aujourdhuiIso()) {
  if (tache.faite) return 'faite'
  const jours = Math.round((new Date(tache.date + 'T12:00:00') - new Date(aujourdhui + 'T12:00:00')) / 86400000)
  if (jours < 0) return 'retard'
  if (jours <= 7) return 'semaine'
  if (jours <= 30) return 'mois'
  return 'plus_tard'
}
export const PERIODES = { retard: 'En retard', semaine: 'Cette semaine', mois: 'Dans le mois', plus_tard: 'Plus tard', faite: 'Faites' }

// ---- Hook partagé (page Planning, tableau de bord) ---------------------------------------------
// `utilisateur` recharge les tâches quand on change de compte. Les actions renvoient une erreur à l'appelant.
// `version` : incrémentée quand le planning change ailleurs (ex. proposition acceptée dans la bulle de l'assistant).
export function usePlanning(utilisateur, version = 0) {
  const [taches, setTaches] = useState(null)
  const [erreur, setErreur] = useState(false)
  const recharger = useCallback(
    () => chargerTaches().then((t) => { setTaches(t); setErreur(false) }, () => setErreur(true)),
    [],
  )
  useEffect(() => { recharger() }, [recharger, utilisateur, version])
  return {
    taches,
    erreur,
    recharger,
    enregistrer: async (t) => { await enregistrerTache(t); await recharger() },
    supprimer: async (id) => { await supprimerTache(id); await recharger() },
    basculer: async (t) => {
      setTaches((liste) => liste?.map((x) => (x.id === t.id ? { ...x, faite: !t.faite } : x))) // retour immédiat
      try {
        await enregistrerTache({ id: t.id, faite: !t.faite })
      } finally {
        await recharger()
      }
    },
    ajouterPlan: async (exploitation, liste, remplacer) => { await ajouterPlan(exploitation, liste, remplacer); await recharger() },
  }
}
