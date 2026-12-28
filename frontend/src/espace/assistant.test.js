import { describe, expect, it } from 'vitest'
import { analyserTexte, lignesRetenues, questionPlan, regrouperConversations, suggestions } from './assistant.js'

const exploitation = { id: 3, nom: 'Champ du nord', culture_nom: 'Blé dur', gouvernorat_nom: 'Béja' }

describe('analyserTexte', () => {
  it('reconnaît paragraphes, listes, gras et titres', () => {
    const blocs = analyserTexte('## Météo\nTemps **doux**.\nSuite du paragraphe.\n\n- un\n- **deux**\n1. a\n2) b')
    expect(blocs.map((b) => b.type)).toEqual(['titre', 'p', 'ul', 'ol'])
    expect(blocs[1].lignes).toHaveLength(2)
    expect(blocs[1].lignes[0]).toEqual([{ gras: false, texte: 'Temps ' }, { gras: true, texte: 'doux' }, { gras: false, texte: '.' }])
    expect(blocs[2].elements[1]).toEqual([{ gras: true, texte: 'deux' }])
    expect(blocs[3].elements).toHaveLength(2)
  })

  it('ne transforme jamais le texte en HTML', () => {
    const [bloc] = analyserTexte('<img src=x onerror=alert(1)>')
    expect(bloc.lignes[0][0].texte).toBe('<img src=x onerror=alert(1)>')
  })

  it('accepte un texte vide', () => {
    expect(analyserTexte('')).toEqual([])
    expect(analyserTexte(null)).toEqual([])
  })
})

describe('regrouperConversations', () => {
  it("classe par ancienneté et retire les groupes vides", () => {
    const maintenant = new Date('2026-12-27T15:00:00')
    const groupes = regrouperConversations([
      { id: 1, date_modification: '2026-12-27T09:00:00' },
      { id: 2, date_modification: '2026-12-24T09:00:00' },
      { id: 3, date_modification: '2026-12-25T09:00:00' },
    ], maintenant)
    expect(groupes.map(([g, l]) => [g, l.map((c) => c.id)])).toEqual([["Aujourd'hui", [1]], ['7 derniers jours', [2, 3]]])
  })
})

describe('questions préparées', () => {
  it('ne contiennent pas le nom donné à l’exploitation', () => {
    expect(questionPlan(exploitation)).toContain('blé dur à Béja')
    expect(questionPlan(exploitation)).not.toContain('Champ du nord')
    expect(suggestions([exploitation]).join(' ')).not.toContain('Champ du nord')
  })

  it('couvrent toutes les exploitations quand aucune n’est choisie', () => {
    expect(questionPlan()).toContain('chacune de mes exploitations')
  })

  it('proposent des questions générales sans exploitation', () => {
    expect(suggestions([]).length).toBeGreaterThan(0)
  })
})

describe('lignesRetenues', () => {
  const plan = { type: 'plan', statut: 'acceptee', contenu: { taches: [{}, {}, {}] } }
  it('toutes les lignes si tout a été accepté', () => {
    expect([...lignesRetenues(plan)]).toEqual([0, 1, 2])
  })
  it('seulement les lignes choisies', () => {
    expect([...lignesRetenues({ ...plan, contenu: { ...plan.contenu, retenues: [2] } })]).toEqual([2])
  })
  it('aucune si refusée ou en attente', () => {
    expect(lignesRetenues({ ...plan, statut: 'refusee' }).size).toBe(0)
  })
})
