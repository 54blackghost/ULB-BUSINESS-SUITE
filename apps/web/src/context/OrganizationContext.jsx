/**
 * Organisation active (espace de travail) et permissions de l'utilisateur dans celle-ci.
 *
 * IMPORTANT : les permissions servent UNIQUEMENT à adapter l'interface (masquer un
 * bouton inutilisable). La sécurité réelle est appliquée par le backend à chaque requête.
 * Modifier ces valeurs dans le navigateur ne donne accès à rien.
 */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useMemo, useState } from 'react'

import { useApi } from './ApiContext.jsx'

const STORAGE_KEY = 'ulb.activeOrganization'
const UUID_RE = /^[0-9a-f-]{36}$/i

const OrganizationContext = createContext(null)

function readStoredId() {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    return value && UUID_RE.test(value) ? value : null
  } catch {
    return null
  }
}

/** Mémorise l'organisation à ouvrir au prochain montage (ex. après acceptation d'une invitation). */
export function rememberActiveOrganization(organizationId) {
  try {
    if (UUID_RE.test(organizationId)) localStorage.setItem(STORAGE_KEY, organizationId)
  } catch {
    /* ignore */
  }
}

export function OrganizationProvider({ children }) {
  const api = useApi()
  const queryClient = useQueryClient()
  const [selectedId, setSelectedId] = useState(readStoredId)

  const query = useQuery({ queryKey: ['me', 'organizations'], queryFn: api.myOrganizations })
  const memberships = useMemo(() => query.data ?? [], [query.data])

  // L'organisation stockée n'est retenue que si l'utilisateur en est toujours membre.
  const active = memberships.find((m) => m.organization.id === selectedId) ?? memberships[0] ?? null

  const switchOrganization = useCallback(
    (organizationId) => {
      setSelectedId(organizationId)
      try {
        localStorage.setItem(STORAGE_KEY, organizationId)
      } catch {
        /* stockage indisponible : le choix vaut pour la session */
      }
      // Évite tout affichage furtif de données de l'organisation précédente.
      queryClient.removeQueries({ queryKey: ['org'] })
    },
    [queryClient],
  )

  const value = useMemo(() => {
    const permissions = new Set(active?.permissions ?? [])
    return {
      memberships,
      active,
      organization: active?.organization ?? null,
      orgId: active?.organization.id ?? null,
      role: active?.role ?? null,
      can: (permission) => permissions.has(permission),
      switchOrganization,
      isLoading: query.isLoading,
      error: query.error,
      refetch: query.refetch,
    }
  }, [memberships, active, switchOrganization, query.isLoading, query.error, query.refetch])

  return <OrganizationContext.Provider value={value}>{children}</OrganizationContext.Provider>
}

export function useOrganization() {
  const value = useContext(OrganizationContext)
  if (!value) throw new Error('useOrganization doit être utilisé dans <OrganizationProvider>')
  return value
}
