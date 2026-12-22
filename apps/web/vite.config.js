/**
 * Configuration Vite.
 *
 * Sécurité : les en-têtes HTTP (dont la Content-Security-Policy) sont appliqués au
 * serveur de prévisualisation (`pnpm preview`, identique au build de production).
 * Le même jeu d'en-têtes doit être configuré sur l'hébergeur en production
 * (voir docs/security/frontend.md). En dev, la CSP est désactivée car le
 * rechargement à chaud de Vite repose sur des scripts inline.
 */
import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

/** Déduit le domaine Frontend API de Clerk depuis la clé publiable (pk_test_<base64>). */
function clerkFrontendApi(publishableKey) {
  try {
    const encoded = publishableKey.split('_')[2] ?? ''
    const decoded = Buffer.from(encoded, 'base64').toString('utf8')
    return decoded.endsWith('$') ? `https://${decoded.slice(0, -1)}` : null
  } catch {
    return null
  }
}

function securityHeaders(env) {
  const api = env.VITE_API_URL ? new URL(env.VITE_API_URL).origin : ''
  const clerk = clerkFrontendApi(env.VITE_CLERK_PUBLISHABLE_KEY ?? '') ?? 'https://*.clerk.accounts.dev'
  const csp = [
    "default-src 'self'",
    `script-src 'self' ${clerk} https://challenges.cloudflare.com`,
    `connect-src 'self' ${api} ${clerk}`,
    "img-src 'self' data: https://img.clerk.com",
    "style-src 'self' 'unsafe-inline'", // requis par les composants Clerk
    "font-src 'self' data:",
    "frame-src https://challenges.cloudflare.com",
    "worker-src 'self' blob:",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join('; ')
  return {
    'Content-Security-Policy': csp,
    'X-Content-Type-Options': 'nosniff',
    'X-Frame-Options': 'DENY',
    'Referrer-Policy': 'strict-origin-when-cross-origin',
    'Permissions-Policy': 'camera=(), microphone=(), geolocation=(), payment=()',
    'Cross-Origin-Opener-Policy': 'same-origin-allow-popups',
  }
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'VITE_')
  return {
    plugins: [react(), tailwindcss()],
    server: { port: 5173, strictPort: true, host: 'localhost' },
    preview: { port: 4173, strictPort: true, headers: securityHeaders(env) },
    build: { sourcemap: false, target: 'es2022' },
    test: {
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.js'],
      globals: true,
    },
  }
})
