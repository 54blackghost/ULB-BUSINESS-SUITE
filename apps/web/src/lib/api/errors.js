/**
 * Erreurs d'API normalisées et traduction des codes métier en messages clairs.
 * Le backend renvoie toujours { error: { code, message, details, request_id } }.
 */

const MESSAGES = {
  network_error: 'Impossible de joindre le serveur. Vérifiez votre connexion.',
  timeout: 'Le serveur met trop de temps à répondre. Réessayez.',
  not_authenticated: 'Votre session a expiré. Reconnectez-vous.',
  authentication_failed: 'Votre session a expiré. Reconnectez-vous.',
  permission_denied: "Vous n'avez pas l'autorisation d'effectuer cette action.",
  not_found: 'Élément introuvable.',
  rate_limited: 'Trop de tentatives. Patientez un instant avant de réessayer.',
  validation_error: 'Certaines informations sont invalides.',
  server_error: 'Une erreur interne est survenue. Notre équipe a été notifiée.',
  seat_limit_reached: "Votre offre a atteint sa limite d'utilisateurs.",
  module_not_in_plan: "Ce logiciel n'est pas inclus dans votre offre.",
  payment_provider_not_configured: 'Le paiement en ligne arrive bientôt. Contactez-nous pour souscrire.',
  privilege_escalation: 'Vous ne pouvez pas accorder plus de droits que les vôtres.',
  owner_only: 'Action réservée au propriétaire (Owner).',
  last_owner: "L'organisation doit conserver au moins un Owner.",
  mfa_required: 'La double authentification (2FA) est requise. Activez-la dans la sécurité de votre compte.',
  reverification_required: 'Confirmez votre identité avec votre second facteur pour continuer.',
  reverification_cancelled: 'Vérification annulée : action non effectuée.',
  last_platform_owner: 'La plateforme doit conserver au moins un Propriétaire.',
  self_staff_change: 'Vous ne pouvez pas modifier votre propre accès.',
}

export class ApiError extends Error {
  constructor(status, error = {}) {
    super(error.message || MESSAGES[error.code] || `Erreur HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.code = error.code ?? 'http_error'
    this.details = error.details ?? null
    this.requestId = error.request_id ?? null
  }

  /** Message à afficher : traduction locale prioritaire, sinon message du serveur. */
  get userMessage() {
    if (['network_error', 'timeout', 'server_error', 'rate_limited', 'authentication_failed'].includes(this.code)) {
      return MESSAGES[this.code]
    }
    return this.message || MESSAGES[this.code] || 'Une erreur est survenue.'
  }

  /** Erreurs par champ pour les formulaires : { champ: "message" }. */
  get fieldErrors() {
    if (this.code !== 'validation_error' || !this.details || typeof this.details !== 'object') return {}
    return Object.fromEntries(
      Object.entries(this.details).map(([field, msgs]) => [field, Array.isArray(msgs) ? msgs.join(' ') : String(msgs)]),
    )
  }
}

export function errorMessage(error) {
  if (error instanceof ApiError) return error.userMessage
  return 'Une erreur inattendue est survenue.'
}
