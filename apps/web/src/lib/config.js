/**
 * Lecture et validation de la configuration publique au démarrage.
 * Une configuration invalide bloque l'application avec un message clair,
 * plutôt que de laisser partir des requêtes vers une URL non sûre.
 */

function readConfig() {
  const apiUrl = import.meta.env.VITE_API_URL
  const clerkKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY
  const errors = []

  let api = null
  try {
    api = new URL(apiUrl)
    const isLocal = ['localhost', '127.0.0.1'].includes(api.hostname)
    if (api.protocol !== 'https:' && !isLocal) errors.push('VITE_API_URL doit utiliser https.')
  } catch {
    errors.push('VITE_API_URL est absente ou invalide.')
  }

  if (!clerkKey || !/^pk_(test|live)_[A-Za-z0-9+/=_-]+$/.test(clerkKey) || clerkKey.includes('REMPLACEZ')) {
    errors.push('VITE_CLERK_PUBLISHABLE_KEY est absente ou invalide.')
  }
  if (clerkKey?.startsWith('sk_')) {
    errors.push('Une clé SECRÈTE Clerk a été placée dans le frontend : retirez-la immédiatement.')
  }

  return {
    apiUrl: api ? api.href.replace(/\/$/, '') : '',
    clerkPublishableKey: clerkKey,
    errors,
  }
}

export const config = readConfig()
