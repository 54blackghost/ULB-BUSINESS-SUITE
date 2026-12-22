import { describe, expect, it } from 'vitest'

import { buildEndpoints } from './api/endpoints.js'
import { computeLine, computeTotals, documentStatus, lineToPayload, toScaled } from './billing.js'

describe('aperçu des montants (identique au serveur)', () => {
  it('reproduit les cas des tests backend', () => {
    // apps/backend/tests/test_billfx.py::test_money_rounding_follows_currency
    expect(computeLine({ quantity: '3', unit_price: '1000', discount_percent: '10', tax_rate: '18' }, 'XOF'))
      .toMatchObject({ subtotal: '2700.00', tax_amount: '486.00', total: '3186.00' })
    expect(computeLine({ quantity: '1.5', unit_price: '9.99', tax_rate: '20' }, 'EUR'))
      .toMatchObject({ subtotal: '14.99', tax_amount: '3.00', total: '17.99' })
    // test_web_editor_payloads : 2 x 50 000, remise 5 %, TVA 18 % => 112 100
    expect(computeTotals([{ quantity: '2', unit_price: '50000', discount_percent: '5', tax_rate: '18' }], 'XOF'))
      .toEqual({ subtotal: '95000.00', tax_total: '17100.00', total: '112100.00' })
  })

  it('arrondit au demi supérieur sans erreur de virgule flottante', () => {
    // 0.1 + 0.2 en float = 0.30000000000000004 ; ici 3 x 0.10 doit donner exactement 0.30
    expect(computeLine({ quantity: '3', unit_price: '0.10' }, 'EUR').total).toBe('0.30')
    expect(computeLine({ quantity: '1', unit_price: '0.5' }, 'XOF').total).toBe('1.00')
    expect(computeLine({ quantity: '1', unit_price: '0.49' }, 'XOF').total).toBe('0.00')
  })

  it('refuse les saisies invalides', () => {
    for (const bad of [{ quantity: '-1', unit_price: '5' }, { quantity: '1', unit_price: 'abc' },
      { quantity: '1', unit_price: '1.234' }, { quantity: '1', unit_price: '5', tax_rate: '101' }]) {
      expect(computeLine(bad, 'XOF')).toBeNull()
    }
    expect(toScaled('1e5', 2)).toBeNull()
    expect(toScaled('12,5', 2)).toBe(1250n)
    expect(computeTotals([{ quantity: '1', unit_price: '' }], 'XOF')).toBeNull()
  })

  it('n’envoie jamais de montant calculé ni de clé locale', () => {
    const payload = lineToPayload({ key: 'x', product_id: '', description: 'A', quantity: 1, unit: '', unit_price: 5,
      discount_percent: '', tax_rate: 18, total: '999' })
    expect(payload).toEqual({ product_id: null, description: 'A', quantity: '1', unit: '', unit_price: '5',
      discount_percent: '0', tax_rate: '18' })
  })
})

describe('statut affiché', () => {
  it('priorise retard et expiration calculés par l’API', () => {
    expect(documentStatus({ status: 'issued', is_overdue: true }).label).toBe('En retard')
    expect(documentStatus({ status: 'sent', is_expired: true }).label).toBe('Expiré')
    expect(documentStatus({ status: 'paid' }).label).toBe('Payée')
  })
})

describe('endpoints BillFX', () => {
  const calls = []
  const api = new Proxy({}, { get: (_, method) => (path, body) => calls.push([method, path, body]) })
  const e = buildEndpoints(api)
  const org = '11111111-1111-4111-8111-111111111111'
  const doc = '22222222-2222-4222-8222-222222222222'

  it('construit les chemins attendus', () => {
    e.bfxIssue(org, doc)
    e.bfxCancel(org, doc, 'Erreur')
    e.bfxRecordPayment(org, doc, { amount: '1' })
    expect(calls).toEqual([
      ['post', `/organizations/${org}/billfx/documents/${doc}/issue/`, undefined],
      ['post', `/organizations/${org}/billfx/documents/${doc}/cancel/`, { reason: 'Erreur' }],
      ['post', `/organizations/${org}/billfx/documents/${doc}/payments/`, { amount: '1' }],
    ])
  })

  it('refuse tout identifiant non UUID', () => {
    expect(() => e.bfxDocument(org, '../settings')).toThrow()
    expect(() => e.bfxVoidPayment(org, 'x/../../', 'r')).toThrow()
    expect(() => e.bfxDocumentAction(org, doc, 'delete')).toThrow()
  })
})
