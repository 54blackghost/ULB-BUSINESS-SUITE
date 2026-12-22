import { describe, expect, it } from 'vitest'

import { compact, isOverdue, localInputToIso, mailHref, phoneHref, tomorrowMorningInput, whatsappHref } from './crm.js'
import { buildEndpoints } from './api/endpoints.js'

describe('liens de contact sûrs', () => {
  it('ne produit que des schémas tel:/mailto:/wa.me', () => {
    expect(phoneHref('+225 07 00 00 00')).toBe('tel:+22507000000')
    expect(whatsappHref('+225 07-00-00-00')).toBe('https://wa.me/22507000000')
    expect(mailHref('a@b.ci')).toBe('mailto:a@b.ci')
  })

  it('refuse les valeurs piégées', () => {
    expect(phoneHref('javascript:alert(1)')).toBeNull()
    expect(whatsappHref('abc')).toBeNull()
    expect(mailHref('javascript:alert(1)//@x.y')).toBeNull()
    expect(mailHref('"><script>@x.y')).toBeNull()
  })
})

describe('utilitaires de formulaire', () => {
  it('compact retire les champs vides', () => {
    expect(compact({ a: '', b: 'x', c: null, d: 0 })).toEqual({ b: 'x', d: 0 })
  })

  it('convertit une date locale en ISO et gère les valeurs invalides', () => {
    expect(localInputToIso('')).toBeNull()
    expect(localInputToIso('n/a')).toBeNull()
    expect(localInputToIso('2026-03-01T09:00')).toMatch(/^2026-03-0\dT\d\d:00:00.000Z$/)
  })

  it('propose demain 09:00', () => {
    expect(tomorrowMorningInput(new Date(2026, 0, 31, 15, 30))).toBe('2026-02-01T09:00')
  })

  it('détecte une relance en retard', () => {
    const now = Date.parse('2026-05-01T12:00:00Z')
    expect(isOverdue({ due_at: '2026-05-01T10:00:00Z', done_at: null }, now)).toBe(true)
    expect(isOverdue({ due_at: '2026-05-01T10:00:00Z', done_at: '2026-05-01T11:00:00Z' }, now)).toBe(false)
  })
})

describe('endpoints CRM', () => {
  const calls = []
  const fake = new Proxy({}, { get: (_, method) => (...args) => calls.push([method, ...args]) })
  const api = buildEndpoints(fake)
  const ORG = '11111111-1111-4111-8111-111111111111'
  const ID = '22222222-2222-4222-8222-222222222222'

  it('construit les chemins attendus', () => {
    api.rfxMoveLead(ORG, ID, ID, 'trop cher')
    expect(calls.at(-1)).toEqual(['post', `/organizations/${ORG}/relancefx/leads/${ID}/move/`,
      { stage_id: ID, lost_reason: 'trop cher' }])
    api.tbAssign(ORG, ID, null)
    expect(calls.at(-1)).toEqual(['post', `/organizations/${ORG}/teambox/conversations/${ID}/assign/`, { user_id: null }])
    api.createContact(ORG, { first_name: 'A' }, { allowDuplicate: true })
    expect(calls.at(-1)[3]).toEqual({ query: { allow_duplicate: 'true' } })
  })

  it('refuse tout identifiant non UUID (anti injection de chemin)', () => {
    expect(() => api.rfxLead(ORG, '../../admin')).toThrow()
    expect(() => api.tbMessages(ORG, `${ID}/../x`)).toThrow()
    expect(() => api.rfxReorderStages(ORG, [ID, 'x'])).toThrow()
    expect(() => api.tbAssign(ORG, ID, 'evil')).toThrow()
  })
})
