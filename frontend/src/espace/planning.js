/*
 * Planning des tâches — couche de données.
 *
 * FRONTEND SEUL pour l'instant : les tâches sont gardées dans ce navigateur (localStorage, une clé par utilisateur)
 * et le plan est proposé par un calendrier type de démonstration (planDemo). Quand le backend existera
 * (app `planning` + appel à l'assistant IA côté serveur, clé API dans .env), seules les fonctions exportées
 * ici changeront :
 *   chargerTaches        → GET    /api/planning/taches/
 *   enregistrerTache     → POST   /api/planning/taches/          (PATCH /api/planning/taches/<id>/)
 *   supprimerTache       → DELETE /api/planning/taches/<id>/
 *   genererPlan          → POST   /api/planning/exploitations/<id>/generer/   (contexte → tâches proposées)
 * Les pages n'appellent rien d'autre.
 */
import { useCallback, useEffect, useState } from 'react'

export const MODE_DEMO = true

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

// ---- Stockage local (temporaire) ---------------------------------------------------------------
const cle = (utilisateur) => `sa_planning_${utilisateur}`
const lire = (utilisateur) => {
  try {
    return JSON.parse(localStorage.getItem(cle(utilisateur))) ?? []
  } catch {
    return []
  }
}
const ecrire = (utilisateur, taches) => localStorage.setItem(cle(utilisateur), JSON.stringify(taches))
const identifiant = () => (crypto.randomUUID ? crypto.randomUUID() : String(Date.now() + Math.random()))
const attendre = (ms) => new Promise((r) => setTimeout(r, ms))

export async function chargerTaches(utilisateur) {
  return lire(utilisateur)
}

export async function enregistrerTache(utilisateur, tache) {
  const taches = lire(utilisateur)
  const nouvelle = { faite: false, source: 'manuel', priorite: 'normale', explication: '', ...tache, id: tache.id ?? identifiant() }
  const i = taches.findIndex((t) => t.id === nouvelle.id)
  if (i >= 0) taches[i] = nouvelle
  else taches.push(nouvelle)
  ecrire(utilisateur, taches)
  return nouvelle
}

export async function supprimerTache(utilisateur, id) {
  ecrire(utilisateur, lire(utilisateur).filter((t) => t.id !== id))
}

/** Ajoute les tâches retenues ; `remplacer` retire d'abord les tâches de l'assistant non faites de l'exploitation. */
export async function ajouterPlan(utilisateur, exploitation, taches, remplacer) {
  const gardees = lire(utilisateur).filter((t) => !(remplacer && t.exploitation === exploitation && t.source === 'assistant' && !t.faite))
  const ajout = taches.map((t) => ({ ...t, id: identifiant(), exploitation, faite: false, source: 'assistant' }))
  ecrire(utilisateur, [...gardees, ...ajout])
  return ajout
}

// ---- Contexte envoyé à l'assistant -------------------------------------------------------------
/**
 * Ce que l'assistant reçoit pour une exploitation : seulement des informations agronomiques
 * (jamais le nom, l'email ou l'identifiant de l'agriculteur). Montré tel quel à l'agriculteur.
 */
export function contexteAssistant(exploitation, reponses, taches, aujourdhui = new Date()) {
  const pr = exploitation.prediction
  const faites = taches.filter((t) => t.exploitation === exploitation.id && t.faite)
  return {
    date: aujourdhui.toISOString().slice(0, 10),
    culture: exploitation.culture_nom,
    code_culture: exploitation.culture,
    categorie: exploitation.categorie,
    categorie_nom: exploitation.categorie_nom,
    gouvernorat: exploitation.gouvernorat_nom,
    delegation: exploitation.delegation || null,
    superficie_ha: exploitation.superficie_ha,
    irrigation: reponses.irrigation || null,
    prevision: pr?.disponible
      ? {
        campagne: pr.campagne,
        rendement_t_ha: pr.rendement_predit_t_ha,
        intervalle_t_ha: [pr.borne_basse_t_ha, pr.borne_haute_t_ha],
        classe: pr.classe,
        risque_faible_rendement: pr.proba_faible_rendement,
        niveau: pr.niveau,
      }
      : null,
    taches_deja_faites: faites.map((t) => ({ titre: t.titre, type: t.type, date: t.date })),
    remarques: reponses.remarques?.trim() || null,
  }
}

/** Interroge l'assistant (démonstration : calendrier type) et renvoie les tâches proposées, non enregistrées. */
export async function genererPlan(contexte) {
  await attendre(1100) // le vrai appel prendra quelques secondes : l'interface gère déjà l'attente
  return planDemo(contexte)
}

// ---- Calendrier type de démonstration ----------------------------------------------------------
// [mois, jour, type, titre, explication, priorite?] — pratiques courantes en Tunisie, indicatives.
const CALENDRIERS = {
  cereales: [
    [9, 20, 'preparation', 'Préparer le sol (labour ou travail superficiel)', 'Un lit de semences fin et rappuyé favorise une levée régulière.'],
    [10, 25, 'fertilisation', 'Apporter la fumure de fond (phosphore)', "Le phosphore s'apporte avant ou au semis ; il soutient l'enracinement."],
    [11, 20, 'semis', 'Semer avec des semences certifiées', 'Semis de mi-novembre à mi-décembre selon les pluies ; adapter la densité au gouvernorat.', 'haute'],
    [12, 20, 'observation', 'Contrôler la levée et la densité du peuplement', 'Repérer tôt les zones mal levées ou attaquées.'],
    [1, 12, 'desherbage', 'Désherber (stade 3 feuilles à début tallage)', 'Les adventices concurrencent la céréale surtout en début de cycle.', 'haute'],
    [1, 28, 'fertilisation', "Premier apport d'azote au tallage", "Fractionner l'azote limite les pertes ; adapter la dose à la pluie reçue."],
    [2, 15, 'observation', 'Surveiller les maladies du feuillage (septoriose, rouille)', 'Les hivers doux et humides favorisent les maladies.'],
    [3, 5, 'fertilisation', "Deuxième apport d'azote à la montaison", "À réduire si le printemps s'annonce sec : l'azote ne sera pas valorisé."],
    [3, 25, 'traitement', 'Traiter seulement si les symptômes dépassent le seuil', 'Un fongicide se justifie sur les dernières feuilles, pas en préventif systématique.'],
    [5, 20, 'preparation', 'Préparer la récolte (moissonneuse, sacs, stockage)', 'Réserver la moissonneuse tôt évite les retards et les pertes à maturité.'],
    [6, 10, 'recolte', 'Récolter à maturité (grain dur, humidité < 14 %)', 'Une récolte tardive augmente l\'égrenage et les pertes.', 'haute'],
    [6, 30, 'observation', 'Noter le rendement réel obtenu', 'Sert à comparer avec la prévision et à améliorer les prochaines campagnes.'],
  ],
  olivier: [
    [9, 10, 'observation', "Surveiller la mouche de l'olive (pièges)", 'Le seuil de traitement se décide sur les captures et les piqûres.'],
    [10, 15, 'traitement', "Traiter contre la mouche si le seuil est atteint", 'Traitement localisé (appâts) plutôt que généralisé.'],
    [11, 15, 'recolte', 'Commencer la récolte des olives', 'Récolter au bon stade de maturité pour la qualité de l\'huile.', 'haute'],
    [12, 20, 'recolte', 'Porter les olives au moulin en moins de 48 h', 'Le stockage prolongé dégrade l\'acidité et la qualité de l\'huile.', 'haute'],
    [1, 20, 'taille', "Tailler après la récolte (taille d'entretien)", "Aérer la frondaison limite l'alternance et les maladies."],
    [2, 15, 'fertilisation', 'Apporter la fumure (azote, potasse, matière organique)', 'Apport de fin d\'hiver, avant la reprise de végétation.'],
    [3, 10, 'desherbage', 'Travailler le sol ou faucher sous les arbres', "Limite la concurrence pour l'eau au printemps."],
    [4, 10, 'traitement', "Surveiller l'œil de paon après les pluies", 'Traitement cuivrique si les taches se multiplient.'],
    [5, 15, 'irrigation', "Irriguer pendant la floraison et la nouaison (si irrigué)", 'Période la plus sensible au manque d\'eau.'],
    [7, 1, 'irrigation', "Irrigations d'été (grossissement des fruits)", "Ajuster les volumes à l'évaporation ; éviter les excès."],
  ],
  arboriculture_fruitiere: [
    [10, 20, 'fertilisation', 'Apporter la fumure organique', 'Le fumier se décompose pendant l\'hiver.'],
    [1, 15, 'taille', "Tailler en hiver (repos végétatif)", 'Équilibrer bois et fruits, supprimer le bois mort.'],
    [2, 10, 'traitement', "Traitement d'hiver (huile blanche, cuivre)", 'Réduit les cochenilles et les maladies avant le débourrement.'],
    [3, 10, 'fertilisation', 'Fertiliser à la reprise de végétation', 'Azote fractionné du débourrement à la nouaison.'],
    [4, 15, 'observation', 'Surveiller pucerons et maladies, éclaircir les fruits', "L'éclaircissage améliore le calibre et limite l'alternance."],
    [5, 15, 'irrigation', 'Irriguer régulièrement (grossissement des fruits)', 'Le manque d\'eau au grossissement réduit le calibre.'],
    [6, 20, 'recolte', 'Récolter au bon stade de maturité', 'Étaler la récolte selon les variétés.', 'haute'],
  ],
  agrumes: [
    [12, 15, 'recolte', 'Récolter les variétés de saison (Maltaise…)', 'Cueillir avec le pédoncule coupé pour une meilleure conservation.', 'haute'],
    [2, 20, 'taille', 'Tailler après la récolte', 'Éclaircir le centre de l\'arbre, supprimer les gourmands.'],
    [3, 10, 'fertilisation', 'Fertiliser (azote, potasse) avant la floraison', 'Fractionner les apports, de préférence en fertigation.'],
    [4, 20, 'irrigation', 'Reprendre les irrigations régulières', 'Floraison et nouaison sont très sensibles au stress hydrique.'],
    [5, 20, 'traitement', 'Surveiller la cératite (mouche des fruits) et les acariens', 'Piégeage pour décider des traitements.'],
    [7, 1, 'irrigation', "Irrigations d'été et contrôle du goutte-à-goutte", 'Vérifier les goutteurs bouchés et l\'uniformité.'],
    [10, 15, 'recolte', 'Récolter les variétés précoces', 'Contrôler la maturité (sucre/acidité) avant la cueillette.'],
  ],
  maraichage: [
    [1, 15, 'semis', 'Préparer la pépinière ou commander les plants', 'Des plants sains limitent les maladies au champ.'],
    [2, 10, 'fertilisation', 'Apporter la fumure de fond et préparer le sol', 'Matière organique bien décomposée et sol meuble.'],
    [3, 10, 'semis', 'Planter (après les dernières gelées)', 'Respecter les écartements recommandés.', 'haute'],
    [3, 25, 'irrigation', 'Régler le goutte-à-goutte', 'Des apports réguliers évitent les fruits éclatés et la nécrose apicale.'],
    [4, 15, 'traitement', 'Surveiller mildiou et Tuta absoluta', 'Piégeage et traitements seulement au seuil.'],
    [5, 10, 'fertilisation', 'Fertigation potassique (grossissement)', 'La potasse améliore le calibre et la qualité.'],
    [6, 5, 'recolte', 'Récolter régulièrement', 'Des cueillettes fréquentes limitent les pertes.', 'haute'],
  ],
  palmier_dattier: [
    [12, 15, 'taille', 'Nettoyer les palmiers (palmes sèches, épines)', 'Facilite les travaux et limite les ravageurs.'],
    [2, 15, 'fertilisation', 'Apporter la fumure organique', 'Apport en cuvette autour du stipe.'],
    [3, 20, 'semis', 'Polliniser les inflorescences femelles', 'La pollinisation conditionne la nouaison.', 'haute'],
    [5, 15, 'taille', 'Éclaircir et attacher les régimes', 'Améliore le calibre et la qualité des dattes.'],
    [6, 15, 'irrigation', "Irriguer régulièrement pendant l'été", 'Le grossissement des dattes demande beaucoup d\'eau.'],
    [8, 20, 'traitement', 'Ensacher les régimes (pluie, ravageurs)', 'Protège contre le ver de la datte et les pluies d\'automne.'],
    [10, 15, 'recolte', 'Récolter (Deglet Nour)', 'Cueillir au bon stade et trier rapidement.', 'haute'],
  ],
  autre: [
    [10, 15, 'preparation', 'Préparer le sol', 'Un sol bien préparé favorise une levée régulière.'],
    [11, 15, 'semis', 'Semer ou planter', 'Adapter la date aux premières pluies.', 'haute'],
    [1, 15, 'desherbage', 'Désherber', 'Limiter la concurrence en début de cycle.'],
    [3, 1, 'observation', 'Surveiller ravageurs et maladies', 'Traiter seulement au seuil de nuisibilité.'],
    [5, 15, 'recolte', 'Récolter', 'Récolter à maturité pour limiter les pertes.', 'haute'],
  ],
}

/** Plan de démonstration : étapes du calendrier type restantes jusqu'à la fin de la campagne (fin août). */
export function planDemo(contexte) {
  const aujourdhui = new Date(contexte.date + 'T12:00:00')
  const debut = aujourdhui.getMonth() + 1 >= 9 ? aujourdhui.getFullYear() : aujourdhui.getFullYear() - 1
  const dejaFaites = new Set(contexte.taches_deja_faites.map((t) => t.titre))
  const enSec = contexte.irrigation === 'non'
  const limite = new Date(aujourdhui)
  limite.setDate(limite.getDate() - 3)

  const taches = (CALENDRIERS[contexte.categorie] ?? CALENDRIERS.autre)
    .map(([mois, jour, type, titre, explication, priorite]) => ({
      date: iso(new Date(mois >= 9 ? debut : debut + 1, mois - 1, jour)), type, titre, explication, priorite: priorite ?? 'normale',
    }))
    .filter((t) => new Date(t.date + 'T12:00:00') >= limite && !dejaFaites.has(t.titre))
    .filter((t) => !(enSec && t.type === 'irrigation'))

  const risque = contexte.prevision?.risque_faible_rendement
  if (risque != null && risque > 0.25) {
    const dans = new Date(aujourdhui)
    dans.setDate(dans.getDate() + 7)
    taches.push({
      date: iso(dans),
      type: 'observation',
      titre: enSec ? "Limiter les dépenses d'intrants tant que les pluies restent faibles" : "Prévoir une irrigation d'appoint aux stades sensibles",
      explication: `Le modèle estime un risque de faible rendement de ${Math.round(risque * 100)} % pour ${contexte.culture.toLowerCase()} à ${contexte.gouvernorat} : adapter les apports à la pluie réellement reçue.`,
      priorite: 'haute',
    })
  }
  return taches.sort((a, b) => a.date.localeCompare(b.date))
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
export function usePlanning(utilisateur) {
  const [taches, setTaches] = useState(null)
  const recharger = useCallback(() => chargerTaches(utilisateur).then(setTaches), [utilisateur])
  useEffect(() => { recharger() }, [recharger])
  return {
    taches,
    recharger,
    enregistrer: async (t) => { await enregistrerTache(utilisateur, t); await recharger() },
    supprimer: async (id) => { await supprimerTache(utilisateur, id); await recharger() },
    basculer: async (t) => { await enregistrerTache(utilisateur, { ...t, faite: !t.faite }); await recharger() },
    ajouterPlan: async (exploitation, liste, remplacer) => { await ajouterPlan(utilisateur, exploitation, liste, remplacer); await recharger() },
  }
}
