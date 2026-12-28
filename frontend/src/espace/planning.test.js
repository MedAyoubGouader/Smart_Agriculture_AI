import { describe, expect, it } from 'vitest'
import { periode } from './planning.js'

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
