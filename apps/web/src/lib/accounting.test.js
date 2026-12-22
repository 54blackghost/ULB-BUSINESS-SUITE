import { describe, expect, it } from 'vitest'

import { entryBalance, entryLineToPayload, fromCents, isBlankLine } from './accounting.js'

const line = (account_id, debit = '', credit = '') => ({ key: Math.random(), account_id, label: '', debit, credit })

describe('entryBalance', () => {
  it('détecte une écriture équilibrée, sans erreur d’arrondi flottant', () => {
    const r = entryBalance([line('a', '0.1'), line('b', '0.2'), line('c', '', '0.3')])
    expect(r).toMatchObject({ debit: '0.30', credit: '0.30', difference: '0.00', balanced: true, invalid: [] })
  })

  it('signale l’écart et les lignes invalides', () => {
    const r = entryBalance([line('a', '100'), line('b', '', '90')])
    expect(r.balanced).toBe(false)
    expect(r.difference).toBe('10.00')
    expect(entryBalance([line('a', '10', '10'), line('b', '', '10')]).invalid).toEqual([0]) // deux côtés
    expect(entryBalance([line('', '10'), line('b', '', '10')]).invalid).toEqual([0]) // montant sans compte
    expect(entryBalance([line('a', '1.234'), line('b', '', '1')]).invalid).toEqual([0]) // 3 décimales
    expect(entryBalance([line('a', '-5'), line('b', '', '5')]).invalid).toEqual([0]) // négatif
  })

  it('exige au moins deux lignes non nulles', () => {
    expect(entryBalance([line('a', '0'), line('b', '', '0')]).balanced).toBe(false)
    expect(entryBalance([line('a')]).balanced).toBe(false)
  })
})

describe('utilitaires', () => {
  it('formate les centimes signés', () => {
    expect(fromCents(5n)).toBe('0.05')
    expect(fromCents(-1250n)).toBe('-12.50')
  })

  it('convertit une ligne en charge utile (virgule décimale acceptée)', () => {
    expect(entryLineToPayload({ account_id: 'x', label: ' Loyer ', debit: '12,5', credit: '' }))
      .toEqual({ account_id: 'x', label: 'Loyer', debit: '12.5', credit: '0' })
    expect(isBlankLine(line(''))).toBe(true)
    expect(isBlankLine(line('a'))).toBe(false)
  })
})
