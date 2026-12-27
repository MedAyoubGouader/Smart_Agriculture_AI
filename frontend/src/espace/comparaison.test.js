import { describe, expect, it } from 'vitest'
import { avantage, etendueAnnees, previsionRelative, previsionUtilisable, resume, serieRelative } from './comparaison.js'

const prev = (valeurs) => ({
  rendement_predit_t_ha: 2, borne_basse_t_ha: 1.5, borne_haute_t_ha: 2.5, moyenne_historique_t_ha: 2,
  ecart_moyenne_pct: 0, proba_faible_rendement: 0.2, classe: 'intermediaire', ...valeurs,
})

describe('previsionUtilisable', () => {
  it('refuse une prévision absente, sans valeur ou non fiable', () => {
    expect(previsionUtilisable(null)).toBe(false)
    expect(previsionUtilisable(prev({ rendement_predit_t_ha: null }))).toBe(false)
    expect(previsionUtilisable(prev({ classe: 'non_fiable' }))).toBe(false)
    expect(previsionUtilisable(prev())).toBe(true)
  })
})

describe('serieRelative', () => {
  it('exprime chaque année en % de la moyenne du gouvernorat', () => {
    const s = serieRelative({ 2019: { r: 1 }, 2020: { r: 3 } }, 2)
    expect(s.unite).toBe('t/ha')
    expect(s.points).toEqual([{ annee: 2019, valeur: 1, pct: 50 }, { annee: 2020, valeur: 3, pct: 150 }])
  })

  it('passe à la production quand la culture n\'a pas de rendement publié', () => {
    const s = serieRelative({ 2020: { r: null, p: 100 }, 2021: { r: null, p: 300 } }, null)
    expect(s.unite).toBe('t')
    expect(s.moyenne).toBe(200)
    expect(s.points.map((p) => p.pct)).toEqual([50, 150])
  })

  it('calcule la moyenne des rendements si le serveur n\'en donne pas', () => {
    expect(serieRelative({ 2020: { r: 2 }, 2021: { r: 4 } }, undefined).moyenne).toBe(3)
  })

  it('renvoie une série vide sans historique', () => {
    expect(serieRelative(null, 2)).toEqual({ unite: 't', moyenne: null, points: [] })
  })
})

describe('etendueAnnees', () => {
  it('couvre les deux séries et l\'année de la prévision', () => {
    const a = { points: [{ annee: 1990 }, { annee: 2020 }] }
    const b = { points: [{ annee: 2006 }, { annee: 2017 }] }
    expect(etendueAnnees([a, b], 2026)).toEqual({ debut: 1990, fin: 2026 })
    expect(etendueAnnees([{ points: [] }], null)).toBeNull()
  })
})

describe('previsionRelative', () => {
  it('ramène la prévision et sa fourchette à la moyenne du gouvernorat', () => {
    const r = previsionRelative(prev({ rendement_predit_t_ha: 2.2 }))
    expect(r.pct).toBeCloseTo(110)
    expect([r.bas, r.haut]).toEqual([75, 125])
    expect(previsionRelative(prev({ moyenne_historique_t_ha: null }))).toBeNull()
  })
})

describe('avantage', () => {
  it('compare les écarts à la moyenne, pas les t/ha', () => {
    // La tomate a plus de t/ha mais s'annonce moins bien que sa moyenne : l'avantage va au blé.
    const tomate = prev({ rendement_predit_t_ha: 55, ecart_moyenne_pct: -12 })
    const ble = prev({ rendement_predit_t_ha: 2, ecart_moyenne_pct: 8 })
    expect(avantage(tomate, ble)).toBe('b')
    expect(avantage(ble, tomate)).toBe('a')
  })

  it('déclare l\'égalité sous 5 points et refuse de trancher sans prévision', () => {
    expect(avantage(prev({ ecart_moyenne_pct: 3 }), prev({ ecart_moyenne_pct: -1 }))).toBe('egal')
    expect(avantage(prev(), null)).toBeNull()
  })
})

describe('resume', () => {
  const base = { gouvernorat: 'Jendouba', campagne: '2025-2026' }

  it('compare les deux cultures et leur risque', () => {
    const texte = resume({
      ...base,
      a: { nom: 'Orge', prevision: prev({ classe: 'favorable', ecart_moyenne_pct: 12.4, proba_faible_rendement: 0.08 }) },
      b: { nom: 'Blé dur', prevision: prev({ ecart_moyenne_pct: 3, proba_faible_rendement: 0.21 }) },
    })
    expect(texte).toBe(
      'À Jendouba en 2025-2026 : orge au-dessus de sa moyenne (+12 %), blé dur dans la normale (+3 %). '
      + 'Risque de faible rendement : 8 % contre 21 %.',
    )
  })

  it('signale la culture sans prévision fiable', () => {
    const texte = resume({
      ...base,
      a: { nom: 'Agrumes', prevision: null },
      b: { nom: 'Orge', prevision: prev({ classe: 'faible', ecart_moyenne_pct: -15 }) },
    })
    expect(texte).toContain('orge s\'annonce en dessous de sa moyenne (−15 %)')
    expect(texte).toContain('Pas de prévision fiable pour agrumes')
  })

  it('donne le message « historique » pour une culture sans modèle', () => {
    const pomme = { nom: 'Pommier', prevision: null, historique: true }
    const orge = { nom: 'Orge', prevision: prev({ classe: 'favorable', ecart_moyenne_pct: 12 }) }
    expect(resume({ ...base, a: pomme, b: orge })).toBe(
      "À Jendouba en 2025-2026, orge s'annonce au-dessus de sa moyenne (+12 %). "
      + 'Pommier : données insuffisantes pour une prévision fiable — historique officiel seulement.',
    )
    expect(resume({ ...base, a: pomme, b: { nom: 'Pêcher', prevision: null, historique: true } }))
      .toBe('Pommier : données insuffisantes pour une prévision fiable — historique officiel seulement. '
        + 'Pêcher : données insuffisantes pour une prévision fiable — historique officiel seulement.')
    expect(avantage(pomme.prevision, orge.prevision)).toBeNull()
  })

  it('se rabat sur l\'historique quand aucune des deux n\'a de prévision', () => {
    expect(resume({ ...base, a: { nom: 'Agrumes', prevision: null }, b: { nom: 'Dattes', prevision: null } }))
      .toContain('seul leur historique est comparé')
  })
})
