import { describe, expect, it } from 'vitest'

import { canManageRole } from './platform.js'
import { isReverificationHint } from './stepUp.js'

describe('canManageRole (miroir de la règle serveur)', () => {
  it('le Propriétaire gère tous les rôles', () => {
    for (const role of ['owner', 'admin', 'support']) expect(canManageRole('owner', role)).toBe(true)
  })
  it("l'Administrateur ne gère que le Support", () => {
    expect(canManageRole('admin', 'support')).toBe(true)
    expect(canManageRole('admin', 'admin')).toBe(false)
    expect(canManageRole('admin', 'owner')).toBe(false)
  })
  it('le Support et les rôles inconnus ne gèrent rien', () => {
    expect(canManageRole('support', 'support')).toBe(false)
    expect(canManageRole('hacker', 'support')).toBe(false)
  })
})

describe('isReverificationHint', () => {
  it("reconnaît l'indice standard renvoyé par le serveur", () => {
    const hint = { clerk_error: { type: 'forbidden', reason: 'reverification-error', metadata: { reverification: { level: 'second_factor', afterMinutes: 10 } } } }
    expect(isReverificationHint(hint)).toBe(true)
  })
  it('refuse toute autre forme', () => {
    expect(isReverificationHint(null)).toBe(false)
    expect(isReverificationHint({ code: 'reverification_required' })).toBe(false)
    expect(isReverificationHint({ clerk_error: { type: 'forbidden', reason: 'other' } })).toBe(false)
  })
})
