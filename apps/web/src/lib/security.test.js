import { describe, expect, it } from 'vitest'

import { safeInternalPath } from '../components/layout/guards.jsx'
import { assertUuid, buildEndpoints } from './api/endpoints.js'

describe('safeInternalPath (anti open-redirect)', () => {
  it.each([
    ['/team', '/team'],
    ['https://evil.com', '/dashboard'],
    ['//evil.com', '/dashboard'],
    ['/\\evil.com', '/dashboard'],
    ['javascript:alert(1)', '/dashboard'],
    [null, '/dashboard'],
  ])('%s -> %s', (input, expected) => {
    expect(safeInternalPath(input)).toBe(expected)
  })
})

describe('endpoints', () => {
  it("refuse un identifiant d'organisation qui n'est pas un UUID (injection de chemin)", () => {
    expect(() => assertUuid('../../admin')).toThrow()
    const api = buildEndpoints({ get: () => {}, post: () => {} })
    expect(() => api.dashboard('1/../../x')).toThrow()
    expect(() => api.activateModule('8f14e45f-ceea-467a-9575-6f1b0c3a1d11', '../billing')).toThrow()
  })
})
