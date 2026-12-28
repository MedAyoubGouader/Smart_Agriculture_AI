import { describe, expect, it } from 'vitest'
import { campagneDuJour, libellePrevision, previsionAncienne } from './predictions.js'

describe('campagneDuJour', () => {
  it('change de campagne en septembre', () => {
    expect(campagneDuJour(new Date(2026, 11, 28))).toBe('2026-2027')
    expect(campagneDuJour(new Date(2026, 7, 31))).toBe('2025-2026')
    expect(campagneDuJour(new Date(2026, 8, 1))).toBe('2026-2027')
  })
})

describe('libellePrevision', () => {
  const decembre = new Date(2026, 11, 28)
  it('signale des prévisions plus anciennes que la campagne en cours', () => {
    expect(previsionAncienne('2025-2026', decembre)).toBe(true)
    expect(libellePrevision('2025-2026', decembre)).toBe('2025-2026 (dernière disponible)')
  })
  it('garde le libellé quand les prévisions couvrent la campagne en cours', () => {
    expect(libellePrevision('2026-2027', decembre)).toBe('2026-2027')
    expect(libellePrevision('2025-2026', new Date(2026, 4, 1))).toBe('2025-2026')
  })
  it('accepte une campagne pas encore chargée', () => {
    expect(libellePrevision(undefined, decembre)).toBe('…')
    expect(libellePrevision('…', decembre)).toBe('…')
  })
})
