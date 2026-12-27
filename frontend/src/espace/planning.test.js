import { describe, expect, it } from 'vitest'
import { contexteAssistant, periode, planDemo } from './planning.js'

const exploitation = {
  id: 7, nom: 'Champ du nord', culture: 'ble_dur', culture_nom: 'Blé dur', categorie: 'cereales', categorie_nom: 'Céréales',
  gouvernorat: 'TN21', gouvernorat_nom: 'Béja', delegation: '', superficie_ha: 12,
  prediction: {
    disponible: true, campagne: '2025-2026', rendement_predit_t_ha: 2.1, borne_basse_t_ha: 1.6, borne_haute_t_ha: 2.6,
    classe: 'faible', proba_faible_rendement: 0.4, niveau: 'regional',
  },
}

describe('contexteAssistant', () => {
  it("n'envoie que des informations agronomiques", () => {
    const c = contexteAssistant(exploitation, { irrigation: 'non', remarques: '  sol argileux ' }, [], new Date('2026-12-04T10:00:00Z'))
    expect(c).toMatchObject({ date: '2026-12-04', culture: 'Blé dur', gouvernorat: 'Béja', irrigation: 'non', remarques: 'sol argileux' })
    expect(c.prevision.intervalle_t_ha).toEqual([1.6, 2.6])
    expect(JSON.stringify(c)).not.toContain('Champ du nord') // le nom donné par l'agriculteur reste local
  })

  it('liste les tâches déjà faites de cette exploitation seulement', () => {
    const taches = [
      { exploitation: 7, faite: true, titre: 'Semer', type: 'semis', date: '2026-11-20' },
      { exploitation: 7, faite: false, titre: 'Désherber', type: 'desherbage', date: '2027-01-12' },
      { exploitation: 8, faite: true, titre: 'Tailler', type: 'taille', date: '2026-11-01' },
    ]
    expect(contexteAssistant(exploitation, {}, taches).taches_deja_faites.map((t) => t.titre)).toEqual(['Semer'])
  })
})

describe('planDemo', () => {
  const contexte = contexteAssistant(exploitation, { irrigation: 'non' }, [], new Date('2026-12-04T10:00:00Z'))

  it('propose les étapes restantes de la campagne, dans l’ordre', () => {
    const plan = planDemo(contexte)
    const dates = plan.map((t) => t.date)
    expect(dates).toEqual([...dates].sort())
    expect(dates[0] >= '2026-12-01').toBe(true)
    expect(dates.at(-1) <= '2027-08-31').toBe(true)
    expect(plan.some((t) => t.titre.startsWith('Semer'))).toBe(false) // semis de novembre déjà passé
  })

  it('tient compte du champ en sec et du risque prévu', () => {
    const plan = planDemo(contexte)
    expect(plan.some((t) => t.type === 'irrigation')).toBe(false)
    expect(plan.some((t) => t.explication.includes('40 %'))).toBe(true)
  })

  it("ne repropose pas une tâche déjà faite", () => {
    const fait = { ...contexte, taches_deja_faites: [{ titre: 'Désherber (stade 3 feuilles à début tallage)' }] }
    expect(planDemo(fait).some((t) => t.type === 'desherbage')).toBe(false)
  })
})

describe('periode', () => {
  it('range les tâches par échéance', () => {
    const t = (date, faite = false) => ({ date, faite })
    expect(periode(t('2026-12-01'), '2026-12-04')).toBe('retard')
    expect(periode(t('2026-12-08'), '2026-12-04')).toBe('semaine')
    expect(periode(t('2026-12-30'), '2026-12-04')).toBe('mois')
    expect(periode(t('2027-03-01'), '2026-12-04')).toBe('plus_tard')
    expect(periode(t('2026-12-01', true), '2026-12-04')).toBe('faite')
  })
})
