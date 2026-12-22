/**
 * Accès aux logiciels FX côté interface.
 *
 * Comme les autres gardes, ModuleGate n'est qu'une aide à la navigation : le backend
 * refuse toute requête vers un logiciel inactif (403 module_inactive) quel que soit l'affichage.
 */
import { useQuery } from '@tanstack/react-query'
import { Lock } from 'lucide-react'
import { Link } from 'react-router'

import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { Button, EmptyState, ErrorState, LoadingState } from '../ui/index.jsx'
import { RequirePermission } from './guards.jsx'

/** Logiciels de l'organisation (même cache que la page « Mes applications »). */
export function useOrgModules() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  return useQuery({
    queryKey: ['org', orgId, 'modules'],
    queryFn: () => api.orgModules(orgId),
    enabled: can('modules.view'),
    staleTime: 60_000,
  })
}

/** Codes des logiciels réellement utilisables : activés ET couverts par l'abonnement. */
export function useUsableModules() {
  const query = useOrgModules()
  const usable = new Set((query.data ?? []).filter((m) => m.is_active && m.is_entitled).map((m) => m.code))
  return { ...query, usable, has: (code) => usable.has(code) }
}

/**
 * Affiche ses enfants si l'un des logiciels `modules` est utilisable et que le rôle
 * possède `permission`. Sinon : message explicatif + lien vers l'activation.
 */
export function ModuleGate({ modules, permission, children }) {
  const { has, isLoading, error, refetch, data } = useUsableModules()
  const codes = Array.isArray(modules) ? modules : [modules]

  if (isLoading) return <LoadingState />
  if (error) return <ErrorState error={error} onRetry={refetch} />
  if (!codes.some(has)) {
    const names = codes.map((c) => data?.find((m) => m.code === c)?.name ?? c).join(' ou ')
    return (
      <EmptyState
        icon={Lock}
        title={`${names} n'est pas activé`}
        description="Activez ce logiciel pour votre organisation (il doit être inclus dans votre offre)."
        action={
          <Link to={`/applications/${codes[0]}`}>
            <Button variant="secondary">Voir le logiciel</Button>
          </Link>
        }
      />
    )
  }
  return permission ? <RequirePermission permission={permission}>{children}</RequirePermission> : children
}
