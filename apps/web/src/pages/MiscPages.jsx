import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, Bell, CheckCheck, Plug } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { RequirePermission } from '../components/layout/guards.jsx'
import { Avatar, Badge, Button, Card, DataTable, EmptyState, ErrorState, LoadingState, PageHeader } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { auditLabel, formatDateTime } from '../lib/format.js'

function Pager({ page, setPage, data }) {
  if (!data?.next && !data?.previous) return null
  return (
    <div className="mt-4 flex justify-end gap-2">
      <Button size="sm" variant="secondary" disabled={!data.previous} onClick={() => setPage(page - 1)}>Précédent</Button>
      <Button size="sm" variant="secondary" disabled={!data.next} onClick={() => setPage(page + 1)}>Suivant</Button>
    </div>
  )
}

/* ------------------------------------------------------------------ Notifications */
const NOTIF_TONE = { info: 'neutral', success: 'success', warning: 'warning', security: 'danger' }

export function NotificationsPage() {
  const api = useApi()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [page, setPage] = useState(1)
  const list = useQuery({ queryKey: ['notifications', page], queryFn: () => api.notifications(page) })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['notifications'] })
  const readAll = useMutation({ mutationFn: api.readAllNotifications, onSuccess: refresh })
  const readOne = useMutation({ mutationFn: (id) => api.readNotification(id), onSuccess: refresh })

  return (
    <>
      <PageHeader
        title="Notifications"
        actions={
          list.data?.unread_count > 0 && (
            <Button variant="secondary" icon={CheckCheck} loading={readAll.isPending} onClick={() => readAll.mutate()}>
              Tout marquer comme lu
            </Button>
          )
        }
      />
      <Card>
        {list.isLoading && <LoadingState />}
        {list.error && <ErrorState error={list.error} onRetry={list.refetch} />}
        {list.data && list.data.results.length === 0 && <EmptyState icon={Bell} title="Aucune notification" />}
        <ul className="divide-y divide-ink-100 dark:divide-ink-800">
          {list.data?.results.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                className="flex w-full items-start gap-3 py-3 text-left"
                onClick={() => {
                  if (!n.is_read) readOne.mutate(n.id)
                  // Le lien vient du serveur mais n'est suivi que s'il est un chemin interne.
                  if (n.link?.startsWith('/') && !n.link.startsWith('//')) navigate(n.link)
                }}
              >
                <span className={`mt-1.5 size-2 shrink-0 rounded-full ${n.is_read ? 'bg-transparent' : 'bg-brand-500'}`} aria-hidden />
                <span className="flex-1">
                  <span className="flex items-center gap-2">
                    <span className={n.is_read ? '' : 'font-semibold'}>{n.title}</span>
                    <Badge tone={NOTIF_TONE[n.type]}>{n.type}</Badge>
                  </span>
                  <span className="mt-0.5 block text-sm text-ink-500 dark:text-ink-400">{n.message}</span>
                </span>
                <time className="text-xs text-ink-400" dateTime={n.created_at}>{formatDateTime(n.created_at)}</time>
              </button>
            </li>
          ))}
        </ul>
        <Pager page={page} setPage={setPage} data={list.data} />
      </Card>
    </>
  )
}

/* ------------------------------------------------------------------ Activité (audit) */
function ActivityContent() {
  const api = useApi()
  const { orgId } = useOrganization()
  const [page, setPage] = useState(1)
  const logs = useQuery({ queryKey: ['org', orgId, 'audit', page], queryFn: () => api.auditLogs(orgId, page) })

  return (
    <>
      <PageHeader title="Historique d'activité" description="Journal infalsifiable des opérations sensibles de votre organisation." />
      <Card>
        {logs.isLoading && <LoadingState />}
        {logs.error && <ErrorState error={logs.error} onRetry={logs.refetch} />}
        {logs.data && (
          <DataTable
            rows={logs.data.results}
            empty={<EmptyState icon={Activity} title="Aucune activité" />}
            columns={[
              {
                key: 'actor',
                header: 'Qui',
                render: (a) => (
                  <span className="flex items-center gap-2">
                    <Avatar name={a.actor?.full_name || a.actor?.email} src={a.actor?.avatar_url} size="sm" />
                    {a.actor?.full_name || a.actor?.email || 'Système'}
                  </span>
                ),
              },
              { key: 'action', header: 'Action', render: (a) => auditLabel(a.action) },
              { key: 'ip', header: 'Adresse IP', render: (a) => <span className="font-mono text-xs">{a.ip_address ?? '—'}</span> },
              { key: 'created_at', header: 'Date', render: (a) => formatDateTime(a.created_at) },
            ]}
          />
        )}
        <Pager page={page} setPage={setPage} data={logs.data} />
      </Card>
    </>
  )
}

export function ActivityPage() {
  return (
    <RequirePermission permission="audit.view">
      <ActivityContent />
    </RequirePermission>
  )
}

/* ------------------------------------------------------------------ Intégrations */
export function IntegrationsPage() {
  return (
    <RequirePermission permission="integrations.view">
      <PageHeader title="Intégrations" description="Connectez WhatsApp, Google, Meta et vos outils de paiement." />
      <Card>
        <EmptyState
          icon={Plug}
          title="Bientôt disponible"
          description="Le registre des intégrations est prêt côté plateforme. Les premiers connecteurs arrivent avec TeamBox et RelanceFX."
        />
      </Card>
    </RequirePermission>
  )
}

/* ------------------------------------------------------------------ 404 */
export function NotFoundPage() {
  return (
    <EmptyState
      title="Page introuvable"
      description="Cette page n'existe pas ou a été déplacée."
      action={<Link to="/dashboard"><Button variant="secondary">Retour au tableau de bord</Button></Link>}
    />
  )
}
