/**
 * RelanceFX — CRM : pipeline Kanban, opportunités, relances et configuration du pipeline.
 *
 * Visibilité : sans la permission relancefx.view_all, l'API ne renvoie que les
 * opportunités dont l'utilisateur est responsable. L'interface n'a donc rien à filtrer.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  Check,
  Clock,
  Pencil,
  Plus,
  Target,
  Trash2,
  TrendingUp,
  Trophy,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useParams } from 'react-router'

import { RelatedDocuments } from '../../components/billing/RelatedDocuments.jsx'
import { ContactLinks, ContactPicker } from '../../components/crm/index.jsx'
import { Can } from '../../components/layout/guards.jsx'
import { ModuleGate } from '../../components/layout/ModuleGate.jsx'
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
  TabLinks,
  Textarea,
} from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import {
  ACTIVITY_LABELS,
  FOLLOWUP_KINDS,
  FOLLOWUP_SCOPES,
  LEAD_SOURCES,
  LEAD_STATUS,
  STAGE_KINDS,
  compact,
  isOverdue,
  localInputToIso,
  toOptions,
  tomorrowMorningInput,
  userName,
} from '../../lib/crm.js'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format.js'
import { useDebouncedValue } from '../../lib/hooks.js'

const BASE = '/apps/relancefx'
const rfxKey = (orgId, ...rest) => ['org', orgId, 'rfx', ...rest]

/** Invalide tout ce qui dépend des opportunités (pipeline, listes, stats, fiches contact). */
function useInvalidateRfx() {
  const queryClient = useQueryClient()
  const { orgId } = useOrganization()
  return () => queryClient.invalidateQueries({ queryKey: rfxKey(orgId) })
}

/* ================================================================== Layout */
export function RelanceFXLayout() {
  return (
    <ModuleGate modules="relancefx" permission="relancefx.view">
      <RelanceFXShell />
    </ModuleGate>
  )
}

function RelanceFXShell() {
  const { can } = useOrganization()
  const tabs = [
    { to: BASE, label: 'Pipeline', end: true },
    { to: `${BASE}/leads`, label: 'Opportunités' },
    { to: `${BASE}/followups`, label: 'Relances' },
    ...(can('relancefx.pipeline') ? [{ to: `${BASE}/settings`, label: 'Paramètres' }] : []),
  ]
  return (
    <>
      <PageHeader title="RelanceFX" description="Suivez vos prospects, relancez au bon moment, concluez plus de ventes." />
      <TabLinks tabs={tabs} NavLinkComponent={NavLink} />
      <Outlet />
    </>
  )
}

/* ================================================================== Création d'opportunité */
/**
 * `defaults` permet de pré-remplir depuis un autre logiciel (ex. TeamBox :
 * contact + source "teambox" + source_reference = conversation).
 */
export function LeadFormModal({ open, onClose, defaults = {}, onSaved }) {
  const api = useApi()
  const { orgId, organization, can } = useOrganization()
  const invalidate = useInvalidateRfx()
  const [contact, setContact] = useState(defaults.contact ?? null)
  const [form, setForm] = useState({
    title: defaults.title ?? '',
    value: '',
    currency: organization?.default_currency ?? 'XOF',
    stage_id: '',
    owner_id: '',
    source: defaults.source ?? 'manual',
    expected_close_date: '',
  })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const stages = useQuery({ queryKey: rfxKey(orgId, 'stages'), queryFn: () => api.rfxStages(orgId), enabled: open })
  const members = useQuery({
    queryKey: rfxKey(orgId, 'members'),
    queryFn: () => api.rfxMembers(orgId),
    enabled: open && can('relancefx.view_all'),
  })

  const save = useMutation({
    mutationFn: () =>
      api.rfxCreateLead(orgId, {
        ...compact(form),
        contact_id: contact?.id,
        ...(defaults.source_reference ? { source_reference: defaults.source_reference } : {}),
      }),
    onSuccess: (lead) => {
      invalidate()
      onSaved?.(lead)
      onClose()
    },
  })
  const errors = save.error?.fieldErrors ?? {}
  const openStages = (stages.data ?? []).filter((s) => s.kind === 'open')

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Nouvelle opportunité"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Annuler</Button>
          <Button loading={save.isPending} disabled={!contact} onClick={() => save.mutate()}>Créer</Button>
        </>
      }
    >
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <div className="sm:col-span-2">
          <ContactPicker value={contact} onChange={setContact} error={errors.contact_id} />
        </div>
        <div className="sm:col-span-2">
          <Input label="Intitulé" value={form.title} onChange={set('title')} maxLength={200} placeholder="Ex. Équipement boutique Cocody" error={errors.title} />
        </div>
        <Input label="Montant estimé" type="number" min="0" step="1" value={form.value} onChange={set('value')} error={errors.value} />
        <Input label="Devise" value={form.currency} onChange={(e) => setForm((f) => ({ ...f, currency: e.target.value.toUpperCase() }))} maxLength={3} error={errors.currency} />
        <Select label="Étape" value={form.stage_id} onChange={set('stage_id')}
          options={[{ value: '', label: 'Première étape' }, ...openStages.map((s) => ({ value: s.id, label: s.name }))]} />
        <Input label="Clôture prévue" type="date" value={form.expected_close_date} onChange={set('expected_close_date')} error={errors.expected_close_date} />
        <Select label="Origine" value={form.source} onChange={set('source')} options={toOptions(LEAD_SOURCES)} />
        {can('relancefx.view_all') && (
          <Select label="Responsable" value={form.owner_id} onChange={set('owner_id')}
            options={[{ value: '', label: 'Moi' }, ...(members.data ?? []).map((m) => ({ value: m.id, label: userName(m) }))]} />
        )}
      </div>
    </Modal>
  )
}

/* ================================================================== Pipeline (Kanban) */
function StatsStrip() {
  const api = useApi()
  const { orgId } = useOrganization()
  const stats = useQuery({ queryKey: rfxKey(orgId, 'stats'), queryFn: () => api.rfxStats(orgId) })
  if (!stats.data) return null
  const s = stats.data
  return (
    <div className="mb-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      <StatCard label="En cours" value={s.open.count} hint={formatMoney(s.open.value, s.currency)} icon={Target} />
      <StatCard label="Gagnées ce mois" value={s.won_this_month.count} hint={formatMoney(s.won_this_month.value, s.currency)} icon={Trophy} />
      <StatCard label="Taux de conversion (90 j)" value={s.conversion_rate_90d === null ? '—' : `${s.conversion_rate_90d} %`} icon={TrendingUp} />
      <StatCard label="Mes relances" value={s.followups.overdue + s.followups.today}
        hint={`${s.followups.overdue} en retard · ${s.followups.today} aujourd'hui`} icon={Clock} />
    </div>
  )
}

/** Demande le motif de perte avant de déplacer une opportunité vers une étape "perdu". */
function LostReasonModal({ onConfirm, onClose, loading }) {
  const [reason, setReason] = useState('')
  return (
    <Modal open onClose={onClose} title="Opportunité perdue"
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button variant="danger" loading={loading} onClick={() => onConfirm(reason)}>Confirmer</Button></>}>
      <Textarea label="Motif (facultatif)" value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} placeholder="Prix, concurrent, pas de budget…" />
    </Modal>
  )
}

function useMoveLead() {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateRfx()
  return useMutation({
    mutationFn: ({ leadId, stageId, lostReason }) => api.rfxMoveLead(orgId, leadId, stageId, lostReason),
    onSettled: invalidate,
  })
}

function LeadCard({ lead, draggable }) {
  return (
    <div
      draggable={draggable}
      onDragStart={(e) => {
        e.dataTransfer.setData('text/plain', lead.id)
        e.dataTransfer.effectAllowed = 'move'
      }}
      className={`rounded-lg bg-white p-3 text-sm shadow-sm ring-1 ring-ink-100 dark:bg-ink-900 dark:ring-ink-800 ${draggable ? 'cursor-grab active:cursor-grabbing' : ''}`}
    >
      <Link to={`${BASE}/leads/${lead.id}`} className="font-medium hover:underline">{lead.title}</Link>
      <p className="truncate text-xs text-ink-500">{lead.contact?.display_name}</p>
      <div className="mt-2 flex items-center justify-between">
        <span className="text-xs font-semibold">{formatMoney(lead.value, lead.currency)}</span>
        <span title={userName(lead.owner)}><Avatar name={userName(lead.owner)} src={lead.owner?.avatar_url} size="sm" /></span>
      </div>
    </div>
  )
}

export function PipelinePage() {
  const api = useApi()
  const { orgId, can, organization } = useOrganization()
  const [creating, setCreating] = useState(false)
  const [overStage, setOverStage] = useState(null)
  const [pendingLost, setPendingLost] = useState(null)
  const move = useMoveLead()
  const pipeline = useQuery({ queryKey: rfxKey(orgId, 'pipeline'), queryFn: () => api.rfxPipeline(orgId) })
  const canMove = can('relancefx.manage')

  const drop = (stage) => (e) => {
    e.preventDefault()
    setOverStage(null)
    const leadId = e.dataTransfer.getData('text/plain')
    const lead = pipeline.data?.leads.find((l) => l.id === leadId)
    if (!lead || lead.stage?.id === stage.id) return
    if (stage.kind === 'lost') setPendingLost({ leadId, stageId: stage.id })
    else move.mutate({ leadId, stageId: stage.id })
  }

  return (
    <>
      <StatsStrip />
      <div className="mb-4 flex items-center justify-between">
        <p className="text-sm text-ink-500">
          {canMove ? 'Glissez une carte pour changer son étape.' : 'Vue en lecture seule.'} Les opportunités closes restent visibles 30 jours.
        </p>
        <Can permission="relancefx.manage">
          <Button icon={Plus} onClick={() => setCreating(true)}>Opportunité</Button>
        </Can>
      </div>
      {move.error && <div className="mb-4"><Alert>{move.error.userMessage}</Alert></div>}
      {pipeline.isLoading && <LoadingState />}
      {pipeline.error && <ErrorState error={pipeline.error} onRetry={pipeline.refetch} />}
      {pipeline.data && (
        <div className="-mx-4 overflow-x-auto px-4 pb-4">
          <div className="flex min-w-max gap-4">
            {pipeline.data.stages.map((stage) => {
              const leads = pipeline.data.leads.filter((l) => l.stage?.id === stage.id)
              const total = leads.reduce((sum, l) => sum + Number(l.value || 0), 0)
              return (
                <section
                  key={stage.id}
                  aria-label={stage.name}
                  onDragOver={canMove ? (e) => { e.preventDefault(); setOverStage(stage.id) } : undefined}
                  onDragLeave={() => setOverStage(null)}
                  onDrop={canMove ? drop(stage) : undefined}
                  className={`flex w-72 flex-col rounded-xl p-3 transition-colors ${
                    overStage === stage.id ? 'bg-brand-100 dark:bg-brand-500/10' : 'bg-ink-100/70 dark:bg-ink-800/50'
                  }`}
                >
                  <header className="mb-3 flex items-center justify-between">
                    <h3 className="flex items-center gap-2 text-sm font-semibold">
                      {stage.name}
                      {stage.kind !== 'open' && <Badge tone={LEAD_STATUS[stage.kind].tone}>{STAGE_KINDS[stage.kind]}</Badge>}
                    </h3>
                    <span className="text-xs text-ink-500">{leads.length}</span>
                  </header>
                  <p className="-mt-2 mb-3 text-xs text-ink-400">{formatMoney(total, organization?.default_currency)}</p>
                  <div className="flex min-h-24 flex-col gap-2">
                    {leads.map((l) => <LeadCard key={l.id} lead={l} draggable={canMove} />)}
                  </div>
                </section>
              )
            })}
          </div>
        </div>
      )}
      {creating && <LeadFormModal open onClose={() => setCreating(false)} />}
      {pendingLost && (
        <LostReasonModal
          loading={move.isPending}
          onClose={() => setPendingLost(null)}
          onConfirm={(reason) => move.mutate({ ...pendingLost, lostReason: reason }, { onSettled: () => setPendingLost(null) })}
        />
      )}
    </>
  )
}

/* ================================================================== Liste des opportunités */
export function LeadsPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const [term, setTerm] = useState('')
  const [status, setStatus] = useState('open')
  const [mine, setMine] = useState(false)
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const q = useDebouncedValue(term.trim())
  const filters = { q, status: status || undefined, owner: mine ? 'me' : undefined, page }
  const leads = useQuery({
    queryKey: rfxKey(orgId, 'leads', filters),
    queryFn: () => api.rfxLeads(orgId, filters),
    placeholderData: (prev) => prev,
  })

  const columns = [
    { key: 'title', header: 'Opportunité', render: (l) => <Link to={`${BASE}/leads/${l.id}`} className="font-medium hover:underline">{l.title}</Link> },
    { key: 'contact', header: 'Contact', render: (l) => l.contact?.display_name },
    { key: 'stage', header: 'Étape', render: (l) => <Badge tone={LEAD_STATUS[l.status]?.tone}>{l.stage?.name}</Badge> },
    { key: 'value', header: 'Montant', className: 'text-right', render: (l) => formatMoney(l.value, l.currency) },
    { key: 'owner', header: 'Responsable', className: 'hidden md:table-cell', render: (l) => userName(l.owner) },
    { key: 'expected_close_date', header: 'Clôture prévue', className: 'hidden lg:table-cell', render: (l) => formatDate(l.expected_close_date) },
  ]
  const reset = (fn) => (e) => { fn(e); setPage(1) }

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="min-w-56 flex-1">
          <Input label="Rechercher" value={term} onChange={reset((e) => setTerm(e.target.value))} placeholder="Intitulé ou contact…" />
        </div>
        <div className="w-44">
          <Select label="Statut" value={status} onChange={reset((e) => setStatus(e.target.value))}
            options={[{ value: '', label: 'Tous' }, ...Object.entries(LEAD_STATUS).map(([value, s]) => ({ value, label: s.label }))]} />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={mine} onChange={reset((e) => setMine(e.target.checked))} /> Mes opportunités
        </label>
        <Can permission="relancefx.manage">
          <Button icon={Plus} onClick={() => setCreating(true)}>Opportunité</Button>
        </Can>
      </div>
      {leads.isLoading && <LoadingState />}
      {leads.error && <ErrorState error={leads.error} onRetry={leads.refetch} />}
      {leads.data && (
        <DataTable columns={columns} rows={leads.data.results}
          empty={<EmptyState icon={Target} title="Aucune opportunité" description="Créez une opportunité ou modifiez les filtres." />} />
      )}
      <Pagination page={page} data={leads.data} onPage={setPage} />
      {creating && <LeadFormModal open onClose={() => setCreating(false)} />}
    </Card>
  )
}

/* ================================================================== Fiche opportunité */
function LeadEditModal({ lead, onClose }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateRfx()
  const [form, setForm] = useState({
    title: lead.title,
    value: lead.value ?? '',
    currency: lead.currency,
    expected_close_date: lead.expected_close_date ?? '',
    owner_id: lead.owner?.id ?? '',
  })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const members = useQuery({ queryKey: rfxKey(orgId, 'members'), queryFn: () => api.rfxMembers(orgId), enabled: can('relancefx.view_all') })
  const save = useMutation({
    mutationFn: () => {
      const data = { title: form.title, currency: form.currency, expected_close_date: form.expected_close_date || null }
      if (form.value !== '') data.value = form.value
      if (can('relancefx.view_all') && form.owner_id) data.owner_id = form.owner_id
      return api.rfxUpdateLead(orgId, lead.id, data)
    },
    onSuccess: () => { invalidate(); onClose() },
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Modal open onClose={onClose} title="Modifier l'opportunité"
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} onClick={() => save.mutate()}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <div className="sm:col-span-2"><Input label="Intitulé" value={form.title} onChange={set('title')} maxLength={200} error={errors.title} /></div>
        <Input label="Montant" type="number" min="0" value={form.value} onChange={set('value')} error={errors.value} />
        <Input label="Devise" value={form.currency} onChange={(e) => setForm((f) => ({ ...f, currency: e.target.value.toUpperCase() }))} maxLength={3} error={errors.currency} />
        <Input label="Clôture prévue" type="date" value={form.expected_close_date} onChange={set('expected_close_date')} error={errors.expected_close_date} />
        {can('relancefx.view_all') && (
          <Select label="Responsable" value={form.owner_id} onChange={set('owner_id')}
            options={(members.data ?? []).map((m) => ({ value: m.id, label: userName(m) }))} />
        )}
      </div>
    </Modal>
  )
}

function FollowUpFormModal({ leadId, onClose }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateRfx()
  const [form, setForm] = useState({ kind: 'call', title: '', due_at: tomorrowMorningInput(), notes: '' })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const save = useMutation({
    mutationFn: () => api.rfxCreateFollowUp(orgId, leadId, { ...form, due_at: localInputToIso(form.due_at) }),
    onSuccess: () => { invalidate(); onClose() },
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Modal open onClose={onClose} title="Planifier une relance"
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} onClick={() => save.mutate()}>Planifier</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <Select label="Type" value={form.kind} onChange={set('kind')} options={toOptions(FOLLOWUP_KINDS)} />
        <Input label="Échéance" type="datetime-local" value={form.due_at} onChange={set('due_at')} error={errors.due_at} />
        <div className="sm:col-span-2"><Input label="Objet" value={form.title} onChange={set('title')} maxLength={200} placeholder="Rappeler pour le devis" error={errors.title} /></div>
        <div className="sm:col-span-2"><Textarea label="Notes" value={form.notes} onChange={set('notes')} maxLength={2000} /></div>
      </div>
    </Modal>
  )
}

function FollowUpRow({ fu, showLead = false }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateRfx()
  const complete = useMutation({ mutationFn: () => api.rfxCompleteFollowUp(orgId, fu.id), onSuccess: invalidate })
  const overdue = isOverdue(fu)
  return (
    <li className="flex items-center gap-3 py-2.5 text-sm">
      <span className={`size-2 shrink-0 rounded-full ${fu.done_at ? 'bg-emerald-500' : overdue ? 'bg-red-500' : 'bg-brand-500'}`} aria-hidden />
      <div className="min-w-0 flex-1">
        <p className={`truncate font-medium ${fu.done_at ? 'text-ink-400 line-through' : ''}`}>
          {FOLLOWUP_KINDS[fu.kind]} · {fu.title}
        </p>
        <p className="truncate text-xs text-ink-500">
          {showLead && <><Link to={`${BASE}/leads/${fu.lead.id}`} className="hover:underline">{fu.lead.title}</Link> ({fu.lead.contact_name}) · </>}
          <span className={overdue ? 'font-medium text-red-600' : ''}>{formatDateTime(fu.due_at)}</span> · {userName(fu.assigned_to)}
        </p>
        {complete.error && <p className="text-xs text-red-600">{complete.error.userMessage}</p>}
      </div>
      {!fu.done_at && can('relancefx.manage') && (
        <Button size="sm" variant="secondary" icon={Check} loading={complete.isPending} onClick={() => complete.mutate()}>Fait</Button>
      )}
    </li>
  )
}

function ActivityTimeline({ leadId }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateRfx()
  const [note, setNote] = useState('')
  const activities = useQuery({ queryKey: rfxKey(orgId, 'activities', leadId), queryFn: () => api.rfxActivities(orgId, leadId) })
  const add = useMutation({ mutationFn: () => api.rfxAddNote(orgId, leadId, note.trim()), onSuccess: () => { setNote(''); invalidate() } })
  return (
    <Card>
      <h2 className="mb-3 font-semibold">Historique</h2>
      {can('relancefx.manage') && (
        <form className="mb-4 space-y-2" onSubmit={(e) => { e.preventDefault(); if (note.trim()) add.mutate() }}>
          <Textarea label="Ajouter une note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={5000} rows={2} />
          {add.error && <Alert>{add.error.userMessage}</Alert>}
          <div className="flex justify-end"><Button type="submit" size="sm" loading={add.isPending} disabled={!note.trim()}>Ajouter</Button></div>
        </form>
      )}
      {activities.isLoading && <LoadingState />}
      <ol className="space-y-3">
        {activities.data?.map((a) => (
          <li key={a.id} className="flex gap-3 text-sm">
            <Avatar name={userName(a.author)} src={a.author?.avatar_url} size="sm" />
            <div className="min-w-0 flex-1">
              <p>
                <span className="font-medium">{a.author ? userName(a.author) : 'Système'}</span>{' '}
                <span className="text-ink-500">{ACTIVITY_LABELS[a.kind] ?? a.kind}</span>
                <span className="ml-2 text-xs text-ink-400">{formatDateTime(a.created_at)}</span>
              </p>
              {a.body && <p className="mt-1 whitespace-pre-wrap text-ink-700 dark:text-ink-300">{a.body}</p>}
            </div>
          </li>
        ))}
      </ol>
    </Card>
  )
}

export function LeadDetailPage() {
  const { leadId } = useParams()
  const api = useApi()
  const { orgId, can } = useOrganization()
  const navigate = useNavigate()
  const invalidate = useInvalidateRfx()
  const move = useMoveLead()
  const [editing, setEditing] = useState(false)
  const [planning, setPlanning] = useState(false)
  const [pendingLost, setPendingLost] = useState(null)

  const lead = useQuery({ queryKey: rfxKey(orgId, 'lead', leadId), queryFn: () => api.rfxLead(orgId, leadId) })
  const stages = useQuery({ queryKey: rfxKey(orgId, 'stages'), queryFn: () => api.rfxStages(orgId) })
  const followups = useQuery({ queryKey: rfxKey(orgId, 'lead-followups', leadId), queryFn: () => api.rfxLeadFollowUps(orgId, leadId) })
  const remove = useMutation({
    mutationFn: () => api.rfxDeleteLead(orgId, leadId),
    onSuccess: () => { invalidate(); navigate(`${BASE}/leads`) },
  })

  if (lead.isLoading) return <LoadingState />
  if (lead.error) return <ErrorState error={lead.error} onRetry={lead.refetch} />
  const l = lead.data
  const status = LEAD_STATUS[l.status]
  const goTo = (stage) => (stage.kind === 'lost' ? setPendingLost({ leadId, stageId: stage.id }) : move.mutate({ leadId, stageId: stage.id }))
  const wonStage = stages.data?.find((s) => s.kind === 'won')
  const lostStage = stages.data?.find((s) => s.kind === 'lost')

  return (
    <>
      <Link to={`${BASE}/leads`} className="mb-4 inline-flex items-center gap-1 text-sm text-ink-500 hover:text-ink-800 dark:hover:text-ink-200">
        <ArrowLeft className="size-4" /> Opportunités
      </Link>
      <Card className="mb-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-semibold">{l.title}</h2>
              <Badge tone={status.tone}>{status.label}</Badge>
            </div>
            <p className="mt-1 text-2xl font-semibold tracking-tight">{formatMoney(l.value, l.currency)}</p>
            {l.status === 'lost' && l.lost_reason && <p className="mt-1 text-sm text-ink-500">Motif : {l.lost_reason}</p>}
          </div>
          <Can permission="relancefx.manage">
            <div className="flex flex-wrap gap-2">
              {l.status === 'open' && wonStage && <Button icon={Trophy} loading={move.isPending} onClick={() => goTo(wonStage)}>Gagnée</Button>}
              {l.status === 'open' && lostStage && <Button variant="secondary" icon={X} onClick={() => goTo(lostStage)}>Perdue</Button>}
              <Button variant="secondary" icon={Pencil} onClick={() => setEditing(true)}>Modifier</Button>
              {can('relancefx.view_all') && (
                <Button variant="ghost" icon={Trash2} loading={remove.isPending}
                  onClick={() => window.confirm('Supprimer définitivement cette opportunité et son historique ?') && remove.mutate()}>
                  Supprimer
                </Button>
              )}
            </div>
          </Can>
        </div>
        {(move.error || remove.error) && <div className="mt-4"><Alert>{(move.error || remove.error).userMessage}</Alert></div>}
        {stages.data && (
          <ol className="mt-5 flex flex-wrap gap-1" aria-label="Étapes du pipeline">
            {stages.data.map((s) => {
              const current = l.stage?.id === s.id
              return (
                <li key={s.id}>
                  <button
                    type="button"
                    disabled={current || !can('relancefx.manage') || move.isPending}
                    onClick={() => goTo(s)}
                    aria-current={current ? 'step' : undefined}
                    className={`rounded-full px-3 py-1 text-xs font-medium ring-1 transition-colors disabled:cursor-default ${
                      current ? 'bg-brand-500 text-ink-900 ring-brand-500' : 'ring-ink-200 hover:bg-ink-100 dark:ring-ink-700 dark:hover:bg-ink-800'
                    }`}
                  >
                    {s.name}
                  </button>
                </li>
              )
            })}
          </ol>
        )}
      </Card>
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <h2 className="mb-1 font-semibold">
              <Link to={`/contacts/${l.contact.id}`} className="hover:underline">{l.contact.display_name}</Link>
            </h2>
            {l.contact.company_name && <p className="mb-3 text-sm text-ink-500">{l.contact.company_name}</p>}
            <ContactLinks contact={l.contact} />
          </Card>
          <Card>
            <dl className="space-y-2 text-sm">
              {[
                ['Responsable', userName(l.owner)],
                ['Origine', LEAD_SOURCES[l.source]],
                ['Clôture prévue', formatDate(l.expected_close_date)],
                ['Créée le', formatDate(l.created_at)],
                ...(l.won_at ? [['Gagnée le', formatDate(l.won_at)]] : []),
                ...(l.lost_at ? [['Perdue le', formatDate(l.lost_at)]] : []),
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4"><dt className="text-ink-400">{k}</dt><dd className="text-right">{v}</dd></div>
              ))}
            </dl>
            {l.source === 'teambox' && l.source_reference && (
              <Link to={`/apps/teambox/${l.source_reference}`} className="mt-3 inline-block text-sm text-brand-700 hover:underline">
                Voir la conversation d'origine →
              </Link>
            )}
          </Card>
          <Card>
            <div className="mb-2 flex items-center justify-between">
              <h2 className="font-semibold">Relances</h2>
              <Can permission="relancefx.manage">
                <Button size="sm" variant="secondary" icon={Plus} onClick={() => setPlanning(true)}>Planifier</Button>
              </Can>
            </div>
            {followups.data?.length === 0 && <p className="text-sm text-ink-400">Aucune relance planifiée.</p>}
            <ul className="divide-y divide-ink-100 dark:divide-ink-800">
              {followups.data?.map((fu) => <FollowUpRow key={fu.id} fu={fu} />)}
            </ul>
          </Card>
        </div>
        <div className="space-y-6 lg:col-span-2">
          <RelatedDocuments title="Facturation (BillFX)" filter={{ source_reference: l.id }}
            newQuery={{ contact: l.contact.id, lead: l.id }} />
          <ActivityTimeline leadId={l.id} />
        </div>
      </div>
      {editing && <LeadEditModal lead={l} onClose={() => setEditing(false)} />}
      {planning && <FollowUpFormModal leadId={l.id} onClose={() => setPlanning(false)} />}
      {pendingLost && (
        <LostReasonModal
          loading={move.isPending}
          onClose={() => setPendingLost(null)}
          onConfirm={(reason) => move.mutate({ ...pendingLost, lostReason: reason }, { onSettled: () => setPendingLost(null) })}
        />
      )}
    </>
  )
}

/* ================================================================== Relances */
export function FollowUpsPage() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const [scope, setScope] = useState('open')
  const [everyone, setEveryone] = useState(false)
  const [page, setPage] = useState(1)
  const filters = { scope, assignee: everyone ? 'all' : undefined, page }
  const followups = useQuery({
    queryKey: rfxKey(orgId, 'followups', filters),
    queryFn: () => api.rfxFollowUps(orgId, filters),
    placeholderData: (prev) => prev,
  })
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {Object.entries(FOLLOWUP_SCOPES).map(([value, label]) => (
          <Button key={value} size="sm" variant={scope === value ? 'primary' : 'secondary'} onClick={() => { setScope(value); setPage(1) }}>
            {label}
          </Button>
        ))}
        {can('relancefx.view_all') && (
          <label className="ml-auto flex items-center gap-2 text-sm">
            <input type="checkbox" checked={everyone} onChange={(e) => { setEveryone(e.target.checked); setPage(1) }} /> Toute l'équipe
          </label>
        )}
      </div>
      {followups.isLoading && <LoadingState />}
      {followups.error && <ErrorState error={followups.error} onRetry={followups.refetch} />}
      {followups.data?.results?.length === 0 && <EmptyState icon={Clock} title="Aucune relance" description="Rien à faire dans cette catégorie." />}
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {followups.data?.results?.map((fu) => <FollowUpRow key={fu.id} fu={fu} showLead />)}
      </ul>
      <Pagination page={page} data={followups.data} onPage={setPage} />
    </Card>
  )
}

/* ================================================================== Paramètres du pipeline */
function StageRow({ stage, index, count, onMove, busy }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateRfx()
  const [name, setName] = useState(stage.name)
  const [probability, setProbability] = useState(stage.probability)
  const dirty = name !== stage.name || Number(probability) !== stage.probability
  const save = useMutation({
    mutationFn: () => api.rfxUpdateStage(orgId, stage.id, { name, probability: Number(probability) }),
    onSuccess: invalidate,
  })
  const remove = useMutation({ mutationFn: () => api.rfxDeleteStage(orgId, stage.id), onSuccess: invalidate })
  const error = save.error || remove.error
  return (
    <li className="py-3">
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col">
          <button type="button" className="text-ink-400 hover:text-ink-800 disabled:opacity-30" disabled={index === 0 || busy} onClick={() => onMove(index, -1)} aria-label="Monter">
            <ArrowUp className="size-4" />
          </button>
          <button type="button" className="text-ink-400 hover:text-ink-800 disabled:opacity-30" disabled={index === count - 1 || busy} onClick={() => onMove(index, 1)} aria-label="Descendre">
            <ArrowDown className="size-4" />
          </button>
        </div>
        <div className="min-w-48 flex-1"><Input label="Nom" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} /></div>
        <div className="w-28"><Input label="Probabilité %" type="number" min="0" max="100" value={probability} onChange={(e) => setProbability(e.target.value)} /></div>
        <div className="pb-2"><Badge tone={LEAD_STATUS[stage.kind].tone}>{STAGE_KINDS[stage.kind]}</Badge></div>
        <Button size="sm" disabled={!dirty || !name.trim()} loading={save.isPending} onClick={() => save.mutate()}>Enregistrer</Button>
        <Button size="sm" variant="ghost" icon={Trash2} loading={remove.isPending} aria-label={`Supprimer ${stage.name}`}
          onClick={() => window.confirm(`Supprimer l'étape « ${stage.name} » ?`) && remove.mutate()} />
      </div>
      {error && <p className="mt-1 text-xs text-red-600" role="alert">{error.userMessage}</p>}
    </li>
  )
}

function PipelineSettingsContent() {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateRfx()
  const [newStage, setNewStage] = useState({ name: '', probability: 20 })
  const stages = useQuery({ queryKey: rfxKey(orgId, 'stages'), queryFn: () => api.rfxStages(orgId) })
  const reorder = useMutation({ mutationFn: (ids) => api.rfxReorderStages(orgId, ids), onSettled: invalidate })
  const create = useMutation({
    mutationFn: () => api.rfxCreateStage(orgId, { name: newStage.name.trim(), probability: Number(newStage.probability), kind: 'open' }),
    onSuccess: () => { setNewStage({ name: '', probability: 20 }); invalidate() },
  })

  const onMove = (index, delta) => {
    const ids = stages.data.map((s) => s.id)
    ;[ids[index], ids[index + delta]] = [ids[index + delta], ids[index]]
    reorder.mutate(ids)
  }

  return (
    <div className="space-y-6">
      <Card>
        <h2 className="font-semibold">Étapes du pipeline</h2>
        <p className="mb-2 text-sm text-ink-500">
          Une étape « Gagné » et une étape « Perdu » sont obligatoires. Une étape contenant des opportunités ne peut pas être supprimée.
        </p>
        {(reorder.error || stages.error) && <Alert>{(reorder.error || stages.error).userMessage}</Alert>}
        {stages.isLoading && <LoadingState />}
        <ul className="divide-y divide-ink-100 dark:divide-ink-800">
          {stages.data?.map((s, i) => (
            <StageRow key={`${s.id}-${s.name}-${s.probability}`} stage={s} index={i} count={stages.data.length} onMove={onMove} busy={reorder.isPending} />
          ))}
        </ul>
      </Card>
      <Card>
        <h2 className="mb-3 font-semibold">Ajouter une étape</h2>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => { e.preventDefault(); if (newStage.name.trim()) create.mutate() }}>
          <div className="min-w-48 flex-1"><Input label="Nom" value={newStage.name} onChange={(e) => setNewStage((s) => ({ ...s, name: e.target.value }))} maxLength={60} /></div>
          <div className="w-28"><Input label="Probabilité %" type="number" min="0" max="100" value={newStage.probability} onChange={(e) => setNewStage((s) => ({ ...s, probability: e.target.value }))} /></div>
          <Button type="submit" icon={Plus} loading={create.isPending} disabled={!newStage.name.trim()}>Ajouter</Button>
        </form>
        {create.error && <div className="mt-3"><Alert>{create.error.userMessage}</Alert></div>}
      </Card>
    </div>
  )
}

export function PipelineSettingsPage() {
  const { can } = useOrganization()
  if (!can('relancefx.pipeline')) {
    return <EmptyState title="Accès restreint" description="La configuration du pipeline est réservée aux responsables." />
  }
  return <PipelineSettingsContent />
}
