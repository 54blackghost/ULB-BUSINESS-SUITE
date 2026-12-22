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
 *   pour que le serveur voie la nouvelle preuve de second facteur) ;
 * - `download()` récupère un fichier (export CSV…) avec les mêmes garanties : le fichier est
 *   téléchargé en mémoire via le token, jamais par un lien contenant un secret.
 */

import { ApiError } from './errors.js'

const DEFAULT_TIMEOUT_MS = 15_000

function newRequestId() {
  return globalThis.crypto?.randomUUID?.().replaceAll('-', '') ?? `${Date.now()}${Math.random()}`.replace('.', '')
}

/**
 * Nom de fichier tiré de Content-Disposition, réduit à un jeu de caractères sûr
 * (pas de chemin, pas de caractères de contrôle) ; null si absent.
 */
export function attachmentName(header) {
  const match = /filename="?([^";]+)"?/i.exec(header ?? '')
  if (!match) return null
  const name = match[1].replace(/[^\w.-]/g, '_').replace(/^\.+/, '').slice(0, 100)
  return name || null
}

export function createApiClient({ baseUrl, getToken, timeoutMs = DEFAULT_TIMEOUT_MS, fetchImpl = globalThis.fetch }) {
  if (!baseUrl) throw new Error('baseUrl requis')

  async function request(method, path, { body, query, signal, freshToken = false, raw = false } = {}, retried = false) {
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
    const headers = { Accept: raw ? '*/*' : 'application/json', 'X-Request-ID': requestId }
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
      return request(method, path, { body, query, signal, raw }, true)
    }
    if (response.status === 204) return null
    if (raw && response.ok) {
      return { blob: await response.blob(), filename: attachmentName(response.headers.get('content-disposition')) }
    }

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
    /** GET d'un fichier : renvoie { blob, filename }. */
    download: (path, options) => request('GET', path, { ...options, raw: true }),
  }
}
