/**
 * Gardes de navigation.
 *
 * Elles améliorent l'expérience (redirections, masquage) mais NE SONT PAS une
 * protection de sécurité : chaque donnée est de toute façon refusée par l'API
 * à un utilisateur non autorisé.
 */
import { useAuth } from '@clerk/react'
import { ShieldOff } from 'lucide-react'
import { Navigate, Outlet, useLocation } from 'react-router'

import { useOrganization } from '../../context/OrganizationContext.jsx'
import { EmptyState, ErrorState, LoadingState } from '../ui/index.jsx'

export function RequireAuth() {
  const { isLoaded, isSignedIn } = useAuth()
  const location = useLocation()
  if (!isLoaded) return <LoadingState />
  if (!isSignedIn) {
    // Chemin interne uniquement : pas de redirection ouverte vers un domaine tiers.
    const redirect = encodeURIComponent(location.pathname + location.search)
    return <Navigate to={`/sign-in?redirect=${redirect}`} replace />
  }
  return <Outlet />
}

export function RequireOrganization() {
  const { isLoading, error, active, refetch } = useOrganization()
  if (isLoading) return <LoadingState label="Chargement de votre espace…" />
  if (error) return <ErrorState error={error} onRetry={refetch} />
  if (!active) return <Navigate to="/organizations/new" replace />
  return <Outlet />
}

/** Affiche ses enfants seulement si le rôle courant possède la permission. */
export function Can({ permission, children, fallback = null }) {
  const { can } = useOrganization()
  return can(permission) ? children : fallback
}

/** Page entière réservée à une permission. */
export function RequirePermission({ permission, children }) {
  const { can } = useOrganization()
  if (!can(permission)) {
    return (
      <EmptyState
        icon={ShieldOff}
        title="Accès restreint"
        description="Votre rôle ne permet pas d'accéder à cette page. Contactez un administrateur de votre organisation."
      />
    )
  }
  return children
}

/** Valide un chemin de redirection interne (anti open-redirect). */
export function safeInternalPath(value, fallback = '/dashboard') {
  if (typeof value !== 'string' || !value.startsWith('/') || value.startsWith('//') || value.includes('\\')) {
    return fallback
  }
  return value
}
