import { describe, expect, it, vi } from 'vitest'

import { attachmentName, createApiClient } from './client.js'
import { ApiError } from './errors.js'

const json = (status, body) =>
  new Response(body === null ? null : JSON.stringify(body), {
    status,
    headers: { 'content-type': 'application/json' },
  })

function setup(responses, token = 'tok') {
  const fetchImpl = vi.fn()
  responses.forEach((r) => fetchImpl.mockResolvedValueOnce(r))
  const getToken = vi.fn().mockResolvedValue(token)
  const api = createApiClient({ baseUrl: 'https://api.ulb.test/api/v1', getToken, fetchImpl })
  return { api, fetchImpl, getToken }
}

describe('createApiClient', () => {
  it('envoie le token en Bearer, sans cookie et sans suivre les redirections', async () => {
    const { api, fetchImpl } = setup([json(200, { ok: true })])
    await expect(api.get('/me/')).resolves.toEqual({ ok: true })
    const [url, init] = fetchImpl.mock.calls[0]
    expect(String(url)).toBe('https://api.ulb.test/api/v1/me/')
    expect(init.headers.Authorization).toBe('Bearer tok')
    expect(init.credentials).toBe('omit')
    expect(init.redirect).toBe('error')
    expect(init.headers['X-Request-ID']).toMatch(/^[A-Za-z0-9]+$/)
  })

  it('refuse les chemins absolus ou vers un autre domaine', async () => {
    const { api, fetchImpl } = setup([])
    await expect(api.get('https://evil.com/x')).rejects.toThrow()
    await expect(api.get('//evil.com/x')).rejects.toThrow()
    expect(fetchImpl).not.toHaveBeenCalled()
  })

  it('normalise les erreurs du backend en ApiError', async () => {
    const { api } = setup([json(403, { error: { code: 'privilege_escalation', message: 'Non.', request_id: 'r1' } })])
    const err = await api.post('/x/', {}).catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(403)
    expect(err.code).toBe('privilege_escalation')
    expect(err.requestId).toBe('r1')
  })

  it('réessaie une seule fois sur 401 avec un token rafraîchi', async () => {
    const { api, fetchImpl, getToken } = setup([json(401, { error: { code: 'authentication_failed' } }), json(200, { ok: 1 })])
    await expect(api.get('/me/')).resolves.toEqual({ ok: 1 })
    expect(fetchImpl).toHaveBeenCalledTimes(2)
    expect(getToken).toHaveBeenLastCalledWith({ skipCache: true })
  })

  it("n'entre pas en boucle sur des 401 répétés", async () => {
    const r = () => json(401, { error: { code: 'authentication_failed' } })
    const { api, fetchImpl } = setup([r(), r(), r()])
    await expect(api.get('/me/')).rejects.toBeInstanceOf(ApiError)
    expect(fetchImpl).toHaveBeenCalledTimes(2)
  })

  it('transforme une panne réseau en erreur network_error', async () => {
    const fetchImpl = vi.fn().mockRejectedValue(new TypeError('Failed to fetch'))
    const api = createApiClient({ baseUrl: 'https://api.ulb.test', getToken: async () => null, fetchImpl })
    const err = await api.get('/x/').catch((e) => e)
    expect(err.code).toBe('network_error')
    expect(err.userMessage).toMatch(/joindre le serveur/)
  })

  it('expose les erreurs de validation par champ', async () => {
    const { api } = setup([json(400, { error: { code: 'validation_error', details: { name: ['Requis.'] } } })])
    const err = await api.post('/organizations/', {}).catch((e) => e)
    expect(err.fieldErrors).toEqual({ name: 'Requis.' })
  })

  it('télécharge un fichier avec le token, sans cookie, et assainit le nom', async () => {
    const file = new Response('a;b\n', {
      status: 200,
      headers: { 'content-type': 'text/csv', 'content-disposition': 'attachment; filename="ecritures_2026.csv"' },
    })
    const { api, fetchImpl } = setup([file])
    const { blob, filename } = await api.download('/organizations/x/countfx/exports/entries.csv', { query: { from: '2026-01-01' } })
    expect(await blob.text()).toBe('a;b\n')
    expect(filename).toBe('ecritures_2026.csv')
    const [url, init] = fetchImpl.mock.calls[0]
    expect(String(url)).toContain('from=2026-01-01')
    expect(init.headers.Authorization).toBe('Bearer tok')
    expect(init.credentials).toBe('omit')
  })

  it('un téléchargement refusé lève une ApiError', async () => {
    const { api } = setup([json(403, { error: { code: 'permission_denied' } })])
    const err = await api.download('/x/').catch((e) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err.status).toBe(403)
  })
})

describe('attachmentName', () => {
  it('neutralise les chemins et caractères dangereux', () => {
    expect(attachmentName('attachment; filename="../../etc/passwd"')).toBe('_.._etc_passwd')
    expect(attachmentName('attachment; filename="a<b>.csv"')).toBe('a_b_.csv')
    expect(attachmentName(null)).toBeNull()
  })
})
