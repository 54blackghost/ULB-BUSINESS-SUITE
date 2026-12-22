/**
 * Pages de la console d'administration ULB.
 *
 * Toute action d'écriture passe par `useStepUp` : si le serveur exige une preuve 2FA
 * récente, la fenêtre de vérification Clerk s'ouvre, puis l'action est rejouée.
 * Les boutons masqués selon le rôle ne sont qu'un confort : le serveur refuse de toute façon.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Ban,
  Building2,
  CheckCircle2,
  CreditCard,
  RotateCcw,
  ScrollText,
  Search,
  ShieldCheck,
  UserCog,
  UserMinus,
  UserPlus,
  Users,
} from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import {
  Alert,
  Avatar,
  Badge,
  Button,
  Card,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Pagination,
  Select,
  StatCard,
  Textarea,
} from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { ApiError } from '../../lib/api/errors.js'
import { auditLabel, formatDate, formatDateTime, formatMoney, SUBSCRIPTION_STATUS } from '../../lib/format.js'
import { useDebouncedValue } from '../../lib/hooks.js'
import { canManageRole, STAFF_ROLES } from '../../lib/platform.js'
import { useStepUp } from '../../lib/stepUp.js'
import { usePlatform } from './PlatformLayout.jsx'

/* ------------------------------------------------------------------ communs */
const ORG_STATUS = {
  active: { label: 'Active', tone: 'success' },
  suspended: { label: 'Suspendue', tone: 'danger' },
  deactivated: { label: 'Désactivée', tone: 'neutral' },
}

/** Erreur de la console : propose la re-vérification si la preuve 2FA a expiré. */
function PlatformError({ error, onRetry }) {
  const api = useApi()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const reverify = useMutation({
    mutationFn: () => stepUp(() => api.confirmMfa()),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['platform'] }),
  })
  if (error?.code !== 'reverification_required') return <ErrorState error={error} onRetry={onRetry} />
  return (
    <EmptyState
      icon={ShieldCheck}
      title="Confirmez votre identité"
      description="Votre dernière vérification 2FA est trop ancienne pour consulter la console. Saisissez un code de votre application."
      action={
        <div className="space-y-3">
          <Button icon={ShieldCheck} loading={reverify.isPending} onClick={() => reverify.mutate()}>Confirmer avec mon code 2FA</Button>
          {reverify.error && <Alert>{reverify.error.userMessage}</Alert>}
        </div>
      }
    />
  )
}

function useQueryState(fn, key) {
  const query = useQuery({ queryKey: ['platform', ...key], queryFn: fn })
  const fallback = query.isLoading ? <LoadingState /> : query.error ? <PlatformError error={query.error} onRetry={query.refetch} /> : null
  return [query, fallback]
}

/** Fenêtre de confirmation avec motif obligatoire (conservé dans l'audit). */
function ReasonModal({ open, onClose, title, description, confirmLabel, danger, mutation }) {
  const [reason, setReason] = useState('')
  const fe = mutation.error instanceof ApiError ? mutation.error.fieldErrors : {}
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Annuler</Button>
          <Button
            variant={danger ? 'danger' : 'primary'}
            disabled={reason.trim().length < 5}
            loading={mutation.isPending}
            onClick={() => mutation.mutate(reason.trim(), { onSuccess: () => { setReason(''); onClose() } })}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {description && <p className="mb-4 text-sm text-ink-600 dark:text-ink-300">{description}</p>}
      <Textarea
        label="Motif (obligatoire, conservé dans le journal d'audit)"
        value={reason}
        maxLength={500}
        onChange={(e) => setReason(e.target.value)}
        error={fe.reason}
      />
      {mutation.error && !fe.reason && <div className="mt-3"><Alert>{mutation.error.userMessage}</Alert></div>}
    </Modal>
  )
}

function SearchBar({ value, onChange, placeholder, children }) {
  return (
    <div className="mb-4 flex flex-wrap items-end gap-3">
      <label className="relative min-w-64 flex-1">
        <span className="sr-only">{placeholder}</span>
        <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-400" aria-hidden />
        <input
          type="search"
          value={value}
          maxLength={100}
          onChange={(e) => onChange(e.target.value)}
          placeholder={placeholder}
          className="block w-full rounded-lg border-0 bg-white py-2 pl-9 pr-3 text-sm ring-1 ring-ink-200 focus:outline-none focus:ring-2 focus:ring-brand-500 dark:bg-ink-900 dark:ring-ink-700"
        />
      </label>
      {children}
    </div>
  )
}

function FilterSelect({ value, onChange, options, label }) {
  return (
    <select
      aria-label={label}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="rounded-lg border-0 bg-white py-2 pl-3 pr-8 text-sm ring-1 ring-ink-200 dark:bg-ink-900 dark:ring-ink-700"
    >
      {options.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

function MfaBadge({ enabled }) {
  return <Badge tone={enabled ? 'success' : 'warning'}>{enabled ? '2FA' : 'Sans 2FA'}</Badge>
}

/* ------------------------------------------------------------------ vue d'ensemble */
export function PlatformOverviewPage() {
  const api = useApi()
  const [q, fallback] = useQueryState(api.platformOverview, ['overview'])
  if (fallback) return fallback
  const { organizations: o, users: u, subscriptions_by_plan: plans, staff } = q.data
  const mfaRate = u.total ? Math.round((u.mfa_enabled / u.total) * 100) : 0

  return (
    <>
      <PageHeader title="Vue d'ensemble" description="État de la plateforme ULB Business Suite." />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Organisations actives" value={o.active} hint={`${o.total} au total · +${o.created_last_30_days} sur 30 jours`} icon={Building2} />
        <StatCard label="Organisations suspendues" value={o.suspended} hint={`${o.deactivated} désactivée(s) par leur propriétaire`} icon={Ban} />
        <StatCard label="Utilisateurs actifs" value={u.active} hint={`${u.total} comptes · +${u.created_last_30_days} sur 30 jours`} icon={Users} />
        <StatCard label="Comptes protégés par 2FA" value={`${mfaRate} %`} hint={`${u.mfa_enabled} compte(s) · équipe ULB : ${staff}`} icon={ShieldCheck} />
      </div>
      <Card className="mt-6">
        <h2 className="mb-3 font-semibold">Abonnements en cours par offre</h2>
        {plans.length ? (
          <DataTable
            rowKey="code"
            rows={plans}
            columns={[
              { key: 'name', header: 'Offre' },
              { key: 'code', header: 'Code', render: (p) => <code className="text-xs">{p.code}</code> },
              { key: 'count', header: 'Organisations', className: 'text-right' },
            ]}
          />
        ) : (
          <EmptyState icon={CreditCard} title="Aucun abonnement en cours" />
        )}
      </Card>
    </>
  )
}

/* ------------------------------------------------------------------ organisations */
export function PlatformOrganizationsPage() {
  const api = useApi()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const term = useDebouncedValue(search)
  const query = { search: term, status, page }
  const [q, fallback] = useQueryState(() => api.platformOrganizations(query), ['organizations', query])

  return (
    <>
      <PageHeader title="Organisations" description="Toutes les entreprises clientes de la plateforme." />
      <Card>
        <SearchBar value={search} onChange={(v) => { setSearch(v); setPage(1) }} placeholder="Nom, identifiant, email…">
          <FilterSelect
            label="Statut"
            value={status}
            onChange={(v) => { setStatus(v); setPage(1) }}
            options={[{ value: '', label: 'Tous les statuts' }, ...Object.entries(ORG_STATUS).map(([value, s]) => ({ value, label: s.label }))]}
          />
        </SearchBar>
        {fallback ?? (
          <>
            <DataTable
              rows={q.data.results}
              empty={<EmptyState icon={Building2} title="Aucune organisation" />}
              columns={[
                {
                  key: 'name',
                  header: 'Organisation',
                  render: (o) => (
                    <Link to={`/platform/organizations/${o.id}`} className="flex items-center gap-3 hover:underline">
                      <Avatar name={o.name} size="sm" />
                      <span>
                        <span className="block font-medium">{o.name}</span>
                        <span className="block text-xs text-ink-400">{o.slug} · {o.country_code}</span>
                      </span>
                    </Link>
                  ),
                },
                { key: 'status', header: 'Statut', render: (o) => <Badge tone={ORG_STATUS[o.status]?.tone}>{ORG_STATUS[o.status]?.label ?? o.status}</Badge> },
                { key: 'plan', header: 'Offre', render: (o) => o.subscription?.plan_name ?? <span className="text-ink-400">Aucune</span> },
                { key: 'member_count', header: 'Membres', className: 'text-right' },
                { key: 'created_at', header: 'Créée le', render: (o) => formatDate(o.created_at) },
              ]}
            />
            <Pagination page={page} data={q.data} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  )
}

function AssignPlanModal({ open, onClose, organizationId }) {
  const api = useApi()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const plans = useQuery({ queryKey: ['platform', 'plans'], queryFn: api.platformPlans, enabled: open })
  const [planCode, setPlanCode] = useState('')
  const [periodDays, setPeriodDays] = useState('')
  const [reason, setReason] = useState('')
  const options = (plans.data ?? []).map((p) => ({
    value: p.code,
    label: `${p.name} — ${Number(p.price) ? formatMoney(p.price, p.currency) : 'Gratuit'}${p.is_public ? '' : ' (sur mesure)'}`,
  }))
  const selected = planCode || options[0]?.value || ''

  const mutation = useMutation({
    mutationFn: () =>
      stepUp(() =>
        api.platformAssignPlan(organizationId, {
          plan_code: selected,
          period_days: periodDays ? Number(periodDays) : null,
          reason: reason.trim(),
        }),
      ),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['platform'] })
      setReason('')
      onClose()
    },
  })
  const fe = mutation.error instanceof ApiError ? mutation.error.fieldErrors : {}

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Attribuer une offre"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Annuler</Button>
          <Button disabled={!selected || reason.trim().length < 5} loading={mutation.isPending} onClick={() => mutation.mutate()}>
            Attribuer
          </Button>
        </>
      }
    >
      <div className="space-y-4">
        <p className="text-sm text-ink-600 dark:text-ink-300">
          L'abonnement actuel est clôturé et remplacé immédiatement, sans paiement en ligne (contrat signé, geste
          commercial…). Les logiciels non inclus dans la nouvelle offre sont désactivés.
        </p>
        {plans.isLoading ? <LoadingState /> : <Select label="Offre" options={options} value={selected} onChange={(e) => setPlanCode(e.target.value)} error={fe.plan_code} />}
        <Input
          label="Durée en jours (facultatif)"
          type="number"
          min={1}
          max={3650}
          value={periodDays}
          onChange={(e) => setPeriodDays(e.target.value)}
          hint="Vide : durée standard de l'offre (30 ou 365 jours ; sans échéance pour l'offre gratuite)."
          error={fe.period_days}
        />
        <Textarea label="Motif (conservé dans le journal d'audit)" value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} error={fe.reason} />
        {mutation.error && !Object.keys(fe).length && <Alert>{mutation.error.userMessage}</Alert>}
      </div>
    </Modal>
  )
}

export function PlatformOrganizationDetailPage() {
  const { organizationId } = useParams()
  const api = useApi()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const { can } = usePlatform()
  const [modal, setModal] = useState(null)
  const [q, fallback] = useQueryState(() => api.platformOrganization(organizationId), ['organizations', organizationId])
  const audit = useQuery({
    queryKey: ['platform', 'audit', { organization: organizationId }],
    queryFn: () => api.platformAuditLogs({ organization: organizationId, page_size: 10 }),
    enabled: can('platform.audit.view'),
  })
  const done = () => queryClient.invalidateQueries({ queryKey: ['platform'] })
  const suspend = useMutation({ mutationFn: (reason) => stepUp(() => api.platformSuspendOrganization(organizationId, reason)), onSuccess: done })
  const reactivate = useMutation({ mutationFn: (reason) => stepUp(() => api.platformReactivateOrganization(organizationId, reason)), onSuccess: done })

  if (fallback) return fallback
  const o = q.data
  const sub = o.subscription
  const subStatus = sub ? SUBSCRIPTION_STATUS[sub.status] : null

  return (
    <>
      <PageHeader
        title={o.name}
        description={`${o.slug} · créée le ${formatDate(o.created_at)}`}
        actions={
          can('platform.organizations.manage') || can('platform.subscriptions.manage') ? (
            <>
              {can('platform.subscriptions.manage') && <Button variant="secondary" icon={CreditCard} onClick={() => setModal('plan')}>Attribuer une offre</Button>}
              {can('platform.organizations.manage') &&
                (o.status === 'active' ? (
                  <Button variant="danger" icon={Ban} onClick={() => setModal('suspend')}>Suspendre</Button>
                ) : (
                  <Button icon={RotateCcw} onClick={() => setModal('reactivate')}>Réactiver</Button>
                ))}
            </>
          ) : null
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <h2 className="mb-3 font-semibold">Informations</h2>
          <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-2">
            {[
              ['Statut', <Badge key="s" tone={ORG_STATUS[o.status]?.tone}>{ORG_STATUS[o.status]?.label ?? o.status}</Badge>],
              ['Raison sociale', o.legal_name || '—'],
              ['Email', o.email || '—'],
              ['Téléphone', o.phone || '—'],
              ['Pays / ville', [o.country_code, o.city].filter(Boolean).join(' · ') || '—'],
              ['Secteur', o.sector || '—'],
              ['Devise / fuseau', `${o.default_currency} · ${o.timezone}`],
              ['2FA obligatoire', o.require_mfa ? 'Oui' : 'Non'],
            ].map(([label, value]) => (
              <div key={label}>
                <dt className="text-ink-400">{label}</dt>
                <dd className="mt-0.5">{value}</dd>
              </div>
            ))}
          </dl>
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Abonnement</h2>
          {sub ? (
            <div className="space-y-2 text-sm">
              <p className="text-lg font-semibold">{sub.plan.name}</p>
              <Badge tone={subStatus?.tone}>{subStatus?.label ?? sub.status}</Badge>
              <p className="text-ink-500">Échéance : {sub.current_period_end ? formatDate(sub.current_period_end) : 'aucune'}</p>
            </div>
          ) : (
            <p className="text-sm text-ink-500">Aucun abonnement en cours.</p>
          )}
          <h3 className="mb-2 mt-5 text-sm font-semibold">Logiciels activés</h3>
          <div className="flex flex-wrap gap-1">
            {o.modules.length ? o.modules.map((m) => <Badge key={m} tone="brand">{m}</Badge>) : <span className="text-sm text-ink-400">Aucun</span>}
          </div>
        </Card>
      </div>
      <Card className="mt-6">
        <h2 className="mb-3 font-semibold">Membres ({o.member_count} actifs)</h2>
        <DataTable
          rows={o.members}
          columns={[
            {
              key: 'user',
              header: 'Membre',
              render: (m) => (
                <Link to={`/platform/users/${m.user.id}`} className="flex items-center gap-3 hover:underline">
                  <Avatar name={m.user.full_name || m.user.email} src={m.user.avatar_url} size="sm" />
                  <span>
                    <span className="block font-medium">{m.user.full_name || '—'}</span>
                    <span className="block text-xs text-ink-400">{m.user.email}</span>
                  </span>
                </Link>
              ),
            },
            { key: 'role', header: 'Rôle', render: (m) => <Badge tone={m.role.slug === 'owner' ? 'brand' : 'neutral'}>{m.role.name}</Badge> },
            { key: 'mfa', header: 'Sécurité', render: (m) => <MfaBadge enabled={m.user.mfa_enabled} /> },
            { key: 'status', header: 'Statut', render: (m) => m.status },
            { key: 'joined_at', header: 'Depuis', render: (m) => formatDate(m.joined_at) },
          ]}
        />
      </Card>
      {can('platform.audit.view') && (
        <Card className="mt-6">
          <h2 className="mb-3 font-semibold">Activité récente</h2>
          {audit.data?.results.length ? <AuditList entries={audit.data.results} /> : <p className="text-sm text-ink-400">Aucune activité.</p>}
        </Card>
      )}
      <AssignPlanModal open={modal === 'plan'} onClose={() => setModal(null)} organizationId={organizationId} />
      <ReasonModal
        open={modal === 'suspend'}
        onClose={() => setModal(null)}
        title={`Suspendre ${o.name}`}
        description="Tous les membres perdent immédiatement l'accès à l'organisation. Les données sont conservées et la suspension est réversible."
        confirmLabel="Suspendre l'organisation"
        danger
        mutation={suspend}
      />
      <ReasonModal
        open={modal === 'reactivate'}
        onClose={() => setModal(null)}
        title={`Réactiver ${o.name}`}
        description="Les membres retrouvent l'accès à l'organisation."
        confirmLabel="Réactiver"
        mutation={reactivate}
      />
    </>
  )
}

/* ------------------------------------------------------------------ utilisateurs */
export function PlatformUsersPage() {
  const api = useApi()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(1)
  const term = useDebouncedValue(search)
  const query = { search: term, status, page }
  const [q, fallback] = useQueryState(() => api.platformUsers(query), ['users', query])

  return (
    <>
      <PageHeader title="Utilisateurs" description="Tous les comptes ULB, toutes organisations confondues." />
      <Card>
        <SearchBar value={search} onChange={(v) => { setSearch(v); setPage(1) }} placeholder="Email, prénom, nom…">
          <FilterSelect
            label="Statut"
            value={status}
            onChange={(v) => { setStatus(v); setPage(1) }}
            options={[{ value: '', label: 'Tous' }, { value: 'active', label: 'Actifs' }, { value: 'inactive', label: 'Désactivés' }]}
          />
        </SearchBar>
        {fallback ?? (
          <>
            <DataTable
              rows={q.data.results}
              empty={<EmptyState icon={Users} title="Aucun utilisateur" />}
              columns={[
                {
                  key: 'user',
                  header: 'Utilisateur',
                  render: (u) => (
                    <Link to={`/platform/users/${u.id}`} className="flex items-center gap-3 hover:underline">
                      <Avatar name={u.full_name || u.email} src={u.avatar_url} size="sm" />
                      <span>
                        <span className="block font-medium">{u.full_name || '—'}</span>
                        <span className="block text-xs text-ink-400">{u.email || 'email inconnu'}</span>
                      </span>
                    </Link>
                  ),
                },
                {
                  key: 'state',
                  header: 'État',
                  render: (u) => (
                    <div className="flex flex-wrap gap-1">
                      <Badge tone={u.is_active ? 'success' : 'danger'}>{u.is_active ? 'Actif' : 'Désactivé'}</Badge>
                      <MfaBadge enabled={u.mfa_enabled} />
                      {u.platform_role && <Badge tone="brand">ULB · {STAFF_ROLES.find((r) => r.value === u.platform_role)?.label}</Badge>}
                    </div>
                  ),
                },
                { key: 'organization_count', header: 'Organisations', className: 'text-right' },
                { key: 'created_at', header: 'Inscrit le', render: (u) => formatDate(u.created_at) },
              ]}
            />
            <Pagination page={page} data={q.data} onPage={setPage} />
          </>
        )}
      </Card>
    </>
  )
}

export function PlatformUserDetailPage() {
  const { userId } = useParams()
  const api = useApi()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const { can, me } = usePlatform()
  const [modal, setModal] = useState(null)
  const [q, fallback] = useQueryState(() => api.platformUser(userId), ['users', userId])
  const done = () => queryClient.invalidateQueries({ queryKey: ['platform'] })
  const deactivate = useMutation({ mutationFn: (reason) => stepUp(() => api.platformDeactivateUser(userId, reason)), onSuccess: done })
  const reactivate = useMutation({ mutationFn: (reason) => stepUp(() => api.platformReactivateUser(userId, reason)), onSuccess: done })

  if (fallback) return fallback
  const u = q.data
  const manageable = can('platform.users.manage') && (!u.platform_role || canManageRole(me.role, u.platform_role))

  return (
    <>
      <PageHeader
        title={u.full_name || u.email || 'Utilisateur'}
        description={`${u.email ?? ''} · inscrit le ${formatDate(u.created_at)}`}
        actions={
          manageable &&
          (u.is_active ? (
            <Button variant="danger" icon={UserMinus} onClick={() => setModal('deactivate')}>Désactiver le compte</Button>
          ) : (
            <Button icon={CheckCircle2} onClick={() => setModal('reactivate')}>Réactiver le compte</Button>
          ))
        }
      />
      <Card>
        <div className="mb-4 flex flex-wrap gap-2">
          <Badge tone={u.is_active ? 'success' : 'danger'}>{u.is_active ? 'Actif' : 'Désactivé'}</Badge>
          <Badge tone={u.email_verified ? 'success' : 'warning'}>{u.email_verified ? 'Email vérifié' : 'Email non vérifié'}</Badge>
          <MfaBadge enabled={u.mfa_enabled} />
          {u.platform_role && <Badge tone="brand">Équipe ULB · {STAFF_ROLES.find((r) => r.value === u.platform_role)?.label}</Badge>}
        </div>
        <h2 className="mb-3 font-semibold">Organisations</h2>
        <DataTable
          rows={u.memberships}
          empty={<p className="text-sm text-ink-400">Membre d'aucune organisation.</p>}
          columns={[
            {
              key: 'organization',
              header: 'Organisation',
              render: (m) => <Link className="font-medium hover:underline" to={`/platform/organizations/${m.organization.id}`}>{m.organization.name}</Link>,
            },
            { key: 'org_status', header: 'Statut org.', render: (m) => <Badge tone={ORG_STATUS[m.organization.status]?.tone}>{ORG_STATUS[m.organization.status]?.label}</Badge> },
            { key: 'role', header: 'Rôle', render: (m) => m.role.name },
            { key: 'status', header: 'Adhésion', render: (m) => m.status },
            { key: 'joined_at', header: 'Depuis', render: (m) => formatDate(m.joined_at) },
          ]}
        />
      </Card>
      <ReasonModal
        open={modal === 'deactivate'}
        onClose={() => setModal(null)}
        title="Désactiver ce compte"
        description="La personne ne peut plus utiliser ULB (toutes ses requêtes sont refusées). Son compte de connexion n'est pas supprimé : la réactivation reste possible."
        confirmLabel="Désactiver"
        danger
        mutation={deactivate}
      />
      <ReasonModal open={modal === 'reactivate'} onClose={() => setModal(null)} title="Réactiver ce compte" confirmLabel="Réactiver" mutation={reactivate} />
    </>
  )
}

/* ------------------------------------------------------------------ équipe ULB */
function GrantStaffModal({ open, onClose, roleOptions }) {
  const api = useApi()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('')
  const selected = role || roleOptions[0]?.value || ''
  const mutation = useMutation({
    mutationFn: () => stepUp(() => api.platformGrantStaff({ email: email.trim(), role: selected })),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['platform'] })
      setEmail('')
      onClose()
    },
  })
  const fe = mutation.error instanceof ApiError ? mutation.error.fieldErrors : {}

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Donner un accès à la console"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Annuler</Button>
          <Button form="grant-form" type="submit" icon={UserPlus} loading={mutation.isPending}>Donner l'accès</Button>
        </>
      }
    >
      <form id="grant-form" className="space-y-4" onSubmit={(e) => { e.preventDefault(); mutation.mutate() }}>
        <Input label="Email de l'employé" type="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} error={fe.email} autoFocus />
        <Select label="Rôle" options={roleOptions} value={selected} onChange={(e) => setRole(e.target.value)} error={fe.role} hint={STAFF_ROLES.find((r) => r.value === selected)?.description} />
        <Alert tone="info">
          L'employé doit déjà avoir créé son compte ULB avec cette adresse (vérifiée). Il devra activer la double
          authentification pour ouvrir la console.
        </Alert>
        {mutation.error && !Object.keys(fe).length && <Alert>{mutation.error.userMessage}</Alert>}
      </form>
    </Modal>
  )
}

export function PlatformTeamPage() {
  const api = useApi()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const { me, can } = usePlatform()
  const [open, setOpen] = useState(false)
  const [actionError, setActionError] = useState(null)
  const [q, fallback] = useQueryState(api.platformStaff, ['staff'])
  const handlers = {
    onSuccess: () => { setActionError(null); queryClient.invalidateQueries({ queryKey: ['platform'] }) },
    onError: setActionError,
  }
  const changeRole = useMutation({ mutationFn: ({ id, role }) => stepUp(() => api.platformChangeStaffRole(id, role)), ...handlers })
  const revoke = useMutation({ mutationFn: (id) => stepUp(() => api.platformRevokeStaff(id)), ...handlers })

  const roleOptions = STAFF_ROLES.filter((r) => canManageRole(me.role, r.value)).map((r) => ({ value: r.value, label: r.label }))
  const canManage = can('platform.staff.manage')

  return (
    <>
      <PageHeader
        title="Équipe ULB"
        description="Les personnes qui administrent la plateforme. Chaque accès est tracé dans le journal d'audit."
        actions={canManage && <Button icon={UserPlus} onClick={() => setOpen(true)}>Ajouter un membre</Button>}
      />
      <Card className="mb-6">
        <div className="grid gap-4 sm:grid-cols-3">
          {STAFF_ROLES.map((r) => (
            <div key={r.value}>
              <p className="flex items-center gap-2 font-medium"><UserCog className="size-4 text-brand-500" aria-hidden /> {r.label}</p>
              <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">{r.description}</p>
            </div>
          ))}
        </div>
      </Card>
      <Card>
        {actionError && <div className="mb-4"><Alert>{actionError.userMessage}</Alert></div>}
        {fallback ?? (
          <DataTable
            rows={q.data}
            columns={[
              {
                key: 'user',
                header: 'Membre',
                render: (s) => (
                  <div className="flex items-center gap-3">
                    <Avatar name={s.user.full_name || s.user.email} src={s.user.avatar_url} size="sm" />
                    <div>
                      <p className="font-medium">{s.user.full_name || '—'}</p>
                      <p className="text-xs text-ink-400">{s.user.email}</p>
                    </div>
                  </div>
                ),
              },
              {
                key: 'role',
                header: 'Rôle',
                render: (s) => {
                  const editable = canManage && s.is_active && s.user.id !== me.user_id && canManageRole(me.role, s.role)
                  return editable ? (
                    <select
                      aria-label={`Rôle de ${s.user.email}`}
                      className="rounded-md bg-transparent py-1 text-sm ring-1 ring-ink-200 dark:ring-ink-700"
                      value={s.role}
                      disabled={changeRole.isPending}
                      onChange={(e) => changeRole.mutate({ id: s.id, role: e.target.value })}
                    >
                      {roleOptions.map((o) => <option key={o.value} value={o.value}>{o.label}</option>)}
                    </select>
                  ) : (
                    <Badge tone={s.role === 'owner' ? 'brand' : 'neutral'}>{s.role_label}</Badge>
                  )
                },
              },
              { key: 'mfa', header: 'Sécurité', render: (s) => <MfaBadge enabled={s.user.mfa_enabled} /> },
              {
                key: 'status',
                header: 'Accès',
                render: (s) => (s.is_active ? <Badge tone="success">Actif</Badge> : <Badge>Révoqué le {formatDate(s.revoked_at)}</Badge>),
              },
              { key: 'granted_by', header: 'Accordé par', render: (s) => s.granted_by?.full_name || s.granted_by?.email || '—' },
              {
                key: 'actions',
                header: '',
                className: 'text-right',
                render: (s) =>
                  canManage && s.is_active && s.user.id !== me.user_id && canManageRole(me.role, s.role) ? (
                    <Button
                      size="sm"
                      variant="ghost"
                      icon={UserMinus}
                      aria-label={`Retirer l'accès de ${s.user.email}`}
                      onClick={() => window.confirm(`Retirer l'accès à la console de ${s.user.email} ?`) && revoke.mutate(s.id)}
                    />
                  ) : null,
              },
            ]}
          />
        )}
      </Card>
      {canManage && <GrantStaffModal open={open} onClose={() => setOpen(false)} roleOptions={roleOptions} />}
    </>
  )
}

/* ------------------------------------------------------------------ audit */
function AuditList({ entries }) {
  return (
    <ul className="divide-y divide-ink-100 dark:divide-ink-800">
      {entries.map((e) => (
        <li key={e.id} className="flex flex-wrap items-start gap-3 py-3 text-sm">
          <Avatar name={e.actor?.full_name || e.actor?.email || 'Système'} src={e.actor?.avatar_url} size="sm" />
          <div className="min-w-0 flex-1">
            <p>
              <span className="font-medium">{e.actor?.full_name || e.actor?.email || 'Système'}</span>{' '}
              {auditLabel(e.action)}
              {e.organization && (
                <>
                  {' · '}
                  <Link className="text-brand-700 hover:underline dark:text-brand-400" to={`/platform/organizations/${e.organization.id}`}>
                    {e.organization.name}
                  </Link>
                </>
              )}
            </p>
            {e.metadata?.reason && <p className="mt-0.5 text-ink-500">Motif : {e.metadata.reason}</p>}
            <p className="mt-0.5 text-xs text-ink-400">
              <code>{e.action}</code>
              {e.ip_address && ` · IP ${e.ip_address}`}
            </p>
          </div>
          <time className="text-xs text-ink-400" dateTime={e.created_at}>{formatDateTime(e.created_at)}</time>
        </li>
      ))}
    </ul>
  )
}

export function PlatformAuditPage() {
  const api = useApi()
  const [scope, setScope] = useState('platform')
  const [page, setPage] = useState(1)
  const query = { scope, page }
  const [q, fallback] = useQueryState(() => api.platformAuditLogs(query), ['audit', query])

  return (
    <>
      <PageHeader title="Journal d'audit" description="Historique infalsifiable (ajout seul) des opérations sensibles." />
      <Card>
        <div className="mb-4">
          <FilterSelect
            label="Périmètre"
            value={scope}
            onChange={(v) => { setScope(v); setPage(1) }}
            options={[
              { value: 'platform', label: "Actions de l'équipe ULB" },
              { value: '', label: 'Toutes les opérations (clients inclus)' },
            ]}
          />
        </div>
        {fallback ??
          (q.data.results.length ? (
            <>
              <AuditList entries={q.data.results} />
              <Pagination page={page} data={q.data} onPage={setPage} />
            </>
          ) : (
            <EmptyState icon={ScrollText} title="Aucune opération enregistrée" />
          ))}
      </Card>
    </>
  )
}
