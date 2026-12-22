/**
 * Client HTTP de l'API ULB Core.
 *
 * Garanties :
 * - le token Clerk est obtenu à chaque requête (jamais stocké par nous) et envoyé
 *   uniquement en en-tête Authorization ;
 * - aucun cookie n'est envoyé à l'API (`credentials: 'omit'`) ;
 * - les redirections sont refusées (un token ne peut pas être relayé ailleurs) ;
 * - délai maximal par requête ; identifiant X-Request-ID pour le support ;
 * - erreurs normalisées en ApiError (format uniforme du backend) ;
 * - un 401 déclenche UNE nouvelle tentative avec un token rafraîchi ;
 * - `freshToken: true` force un token neuf (ex. juste après une re-vérification 2FA,
 *   pour que le serveur voie la nouvelle preuve de second facteur).
 */

import { ApiError } from './errors.js'

const DEFAULT_TIMEOUT_MS = 15_000

function newRequestId() {
  return globalThis.crypto?.randomUUID?.().replaceAll('-', '') ?? `${Date.now()}${Math.random()}`.replace('.', '')
}

export function createApiClient({ baseUrl, getToken, timeoutMs = DEFAULT_TIMEOUT_MS, fetchImpl = globalThis.fetch }) {
  if (!baseUrl) throw new Error('baseUrl requis')

  async function request(method, path, { body, query, signal, freshToken = false } = {}, retried = false) {
    // Seuls des chemins relatifs à l'API sont acceptés : impossible de viser un autre domaine.
    if (typeof path !== 'string' || !path.startsWith('/') || path.startsWith('//')) {
      throw new Error(`Chemin d'API invalide : ${path}`)
    }
    const url = new URL(baseUrl + path)
    if (query) {
      for (const [key, value] of Object.entries(query)) {
        if (value !== undefined && value !== null && value !== '') url.searchParams.set(key, String(value))
      }
    }

    const token = await getToken({ skipCache: retried || freshToken })
    const requestId = newRequestId()
    const headers = { Accept: 'application/json', 'X-Request-ID': requestId }
    if (token) headers.Authorization = `Bearer ${token}`
    if (body !== undefined) headers['Content-Type'] = 'application/json'

    const timeout = AbortSignal.timeout(timeoutMs)
    let response
    try {
      response = await fetchImpl(url, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        credentials: 'omit',
        redirect: 'error',
        cache: 'no-store',
        signal: signal ? AbortSignal.any([signal, timeout]) : timeout,
      })
    } catch (err) {
      if (err?.name === 'AbortError' && signal?.aborted) throw err
      const code = err?.name === 'TimeoutError' ? 'timeout' : 'network_error'
      throw new ApiError(0, { code, message: '', request_id: requestId })
    }

    if (response.status === 401 && !retried) {
      return request(method, path, { body, query, signal }, true)
    }
    if (response.status === 204) return null

    const isJson = (response.headers.get('content-type') ?? '').includes('application/json')
    const data = isJson ? await response.json().catch(() => null) : null

    if (!response.ok) {
      throw new ApiError(response.status, data?.error ?? { code: 'http_error', request_id: requestId })
    }
    return data
  }

  return {
    get: (path, options) => request('GET', path, options),
    post: (path, body, options) => request('POST', path, { ...options, body: body ?? {} }),
    patch: (path, body, options) => request('PATCH', path, { ...options, body }),
    delete: (path, body, options) => request('DELETE', path, { ...options, body }),
  }
}
