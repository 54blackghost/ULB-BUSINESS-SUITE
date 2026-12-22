import { useQuery } from '@tanstack/react-query'
import { AppWindow, ArrowRight, Bell, CreditCard, Users } from 'lucide-react'
import { Link } from 'react-router'

import { Avatar, Badge, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader, StatCard } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { auditLabel, formatDate, formatDateTime, SUBSCRIPTION_STATUS } from '../lib/format.js'
import { ModuleIcon } from '../lib/modules.jsx'

export default function DashboardPage() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const dashboard = useQuery({ queryKey: ['org', orgId, 'dashboard'], queryFn: () => api.dashboard(orgId) })
  const modules = useQuery({
    queryKey: ['org', orgId, 'modules'],
    queryFn: () => api.orgModules(orgId),
    enabled: can('modules.view'),
  })

  if (dashboard.isLoading) return <LoadingState />
  if (dashboard.error) return <ErrorState error={dashboard.error} onRetry={dashboard.refetch} />

  const d = dashboard.data
  const activeModules = (modules.data ?? []).filter((m) => m.is_active)
  const sub = d.subscription
  const status = sub ? SUBSCRIPTION_STATUS[sub.status] : null

  return (
    <>
      <PageHeader
        title={`Bonjour 👋`}
        description={`Voici l'essentiel de ${d.organization.name} aujourd'hui.`}
        actions={
          can('modules.activate') && (
            <Link to="/applications">
              <Button icon={AppWindow}>Catalogue des logiciels</Button>
            </Link>
          )
        }
      />

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Logiciels actifs" value={d.modules.active.length} hint={`${d.modules.entitled.length} inclus dans votre offre`} icon={AppWindow} />
        {d.members && (
          <StatCard
            label="Membres"
            value={d.members.active}
            hint={`${d.members.pending_invitations} invitation(s) en attente${d.members.max_users ? ` · limite ${d.members.max_users}` : ''}`}
            icon={Users}
          />
        )}
        {sub !== undefined && (
          <StatCard label="Offre" value={sub?.plan.name ?? 'Aucune'} hint={status?.label} icon={CreditCard} />
        )}
        <StatCard label="Notifications" value={d.unread_notifications} hint="non lues" icon={Bell} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="font-semibold">Mes applications</h2>
            <Link to="/applications" className="flex items-center gap-1 text-sm text-brand-600 hover:underline dark:text-brand-400">
              Tout voir <ArrowRight className="size-4" />
            </Link>
          </div>
          {activeModules.length === 0 ? (
            <EmptyState
              icon={AppWindow}
              title="Aucun logiciel activé"
              description="Activez les logiciels inclus dans votre offre pour commencer."
            />
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {activeModules.map((m) => {
                return (
                  <Link
                    key={m.code}
                    to={`/applications/${m.code}`}
                    className="flex items-center gap-3 rounded-lg p-3 ring-1 ring-ink-100 transition hover:ring-brand-400 dark:ring-ink-800"
                  >
                    <span className="rounded-lg bg-ink-900 p-2.5 text-brand-500">
                      <ModuleIcon icon={m.icon} className="size-5" />
                    </span>
                    <span>
                      <span className="block font-medium">{m.name}</span>
                      <span className="block text-xs text-ink-400">{m.category}</span>
                    </span>
                  </Link>
                )
              })}
            </div>
          )}
        </Card>

        <Card>
          <h2 className="mb-4 font-semibold">Abonnement</h2>
          {sub ? (
            <div className="space-y-3 text-sm">
              <div className="flex items-center justify-between">
                <span className="text-lg font-semibold">{sub.plan.name}</span>
                <Badge tone={status?.tone}>{status?.label}</Badge>
              </div>
              {sub.trial_ends_at && <p className="text-ink-500">Essai jusqu'au {formatDate(sub.trial_ends_at)}</p>}
              {sub.current_period_end && !sub.trial_ends_at && (
                <p className="text-ink-500">Renouvellement le {formatDate(sub.current_period_end)}</p>
              )}
              <Link to="/billing">
                <Button variant="secondary" className="mt-2 w-full">Gérer l'abonnement</Button>
              </Link>
            </div>
          ) : (
            <p className="text-sm text-ink-500">{sub === null ? 'Aucun abonnement actif.' : 'Accès réservé aux gestionnaires.'}</p>
          )}
        </Card>
      </div>

      {d.recent_activity && (
        <Card className="mt-6">
          <h2 className="mb-4 font-semibold">Activité récente</h2>
          {d.recent_activity.length === 0 ? (
            <p className="text-sm text-ink-500">Aucune activité pour le moment.</p>
          ) : (
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {d.recent_activity.map((a) => (
                <li key={a.id} className="flex items-center gap-3 py-2.5 text-sm">
                  <Avatar name={a.actor?.full_name || a.actor?.email} src={a.actor?.avatar_url} size="sm" />
                  <span className="flex-1">
                    <span className="font-medium">{a.actor?.full_name || a.actor?.email || 'Système'}</span>{' '}
                    <span className="text-ink-500">{auditLabel(a.action)}</span>
                  </span>
                  <time className="text-xs text-ink-400" dateTime={a.created_at}>
                    {formatDateTime(a.created_at)}
                  </time>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </>
  )
}
