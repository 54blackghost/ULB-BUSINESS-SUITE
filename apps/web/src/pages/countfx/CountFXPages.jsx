/**
 * CountFX — Comptabilité : tableau de bord, écritures, dépenses, grand livre, balance,
 * compte de résultat, plan comptable, paramètres et export.
 *
 * Rappels de sécurité :
 * - l'équilibre affiché pendant la saisie est un aperçu (lib/accounting.js) : c'est le serveur qui
 *   refuse une écriture déséquilibrée, une période clôturée ou un compte inactif ;
 * - une écriture validée est définitive : seule une contre-passation (countfx.reverse) la corrige ;
 * - les écritures issues de BillFX ne se corrigent que dans BillFX (avoir, annulation de paiement) ;
 * - l'export CSV est téléchargé en mémoire avec le token (jamais par une URL contenant un secret)
 *   et chaque export est audité côté serveur.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  Check,
  Download,
  Landmark,
  Lock,
  Pencil,
  Plus,
  RefreshCw,
  Scale,
  Trash2,
  TrendingDown,
  TrendingUp,
  Undo2,
  Wallet,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useParams, useSearchParams } from 'react-router'

import { Can } from '../../components/layout/guards.jsx'
import { ModuleGate } from '../../components/layout/ModuleGate.jsx'
import {
  Alert,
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
} from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import {
  ACCOUNT_CLASSES,
  ENTRY_SOURCES,
  ENTRY_STATUS,
  EXPENSE_METHODS,
  JOURNAL_KINDS,
  MONTHS,
  UNPOSTED_EVENTS,
  UNPOSTED_REASONS,
  accountLabel,
  emptyEntryLine,
  entryBalance,
  entryLineToPayload,
  isBlankLine,
  saveBlob,
} from '../../lib/accounting.js'
import { todayInput } from '../../lib/billing.js'
import { userName } from '../../lib/crm.js'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format.js'
import { useDebouncedValue } from '../../lib/hooks.js'

export const BASE = '/apps/countfx'
const cfxKey = (orgId, ...rest) => ['org', orgId, 'cfx', ...rest]
const entryLink = (entry) => `${BASE}/entries/${entry.id}`
const UUID_RE = /^[0-9a-f-]{36}$/i

function useInvalidateCfx() {
  const queryClient = useQueryClient()
  const { orgId } = useOrganization()
  return () => queryClient.invalidateQueries({ queryKey: cfxKey(orgId) })
}

function useCurrency() {
  const { organization } = useOrganization()
  return organization?.default_currency ?? 'XOF'
}

/** Comptes actifs (liste complète, non paginée côté API). */
function useAccounts({ activeOnly = true } = {}) {
  const api = useApi()
  const { orgId } = useOrganization()
  return useQuery({
    queryKey: cfxKey(orgId, 'accounts', activeOnly ? 'active' : 'all'),
    queryFn: () => api.cfxAccounts(orgId, activeOnly ? { active: 'true' } : {}),
    staleTime: 60_000,
  })
}

function useJournals() {
  const api = useApi()
  const { orgId } = useOrganization()
  return useQuery({ queryKey: cfxKey(orgId, 'journals'), queryFn: () => api.cfxJournals(orgId), staleTime: 300_000 })
}

const Amount = ({ value, currency, className = '' }) => (
  <span className={`tabular-nums ${className}`}>{Number(value) ? formatMoney(value, currency) : '—'}</span>
)

/* ================================================================== Layout */
export function CountFXLayout() {
  return (
    <ModuleGate modules="countfx" permission="countfx.view">
      <CountFXShell />
    </ModuleGate>
  )
}

function CountFXShell() {
  const { can } = useOrganization()
  const tabs = [
    { to: BASE, label: 'Tableau de bord', end: true },
    { to: `${BASE}/entries`, label: 'Écritures' },
    { to: `${BASE}/ledger`, label: 'Grand livre' },
    { to: `${BASE}/trial-balance`, label: 'Balance' },
    { to: `${BASE}/income-statement`, label: 'Résultat' },
    { to: `${BASE}/accounts`, label: 'Plan comptable' },
    ...(can('countfx.settings') || can('countfx.export') ? [{ to: `${BASE}/settings`, label: 'Paramètres' }] : []),
  ]
  return (
    <>
      <PageHeader title="CountFX" description="Comptabilité simplifiée : écritures, trésorerie, TVA et états financiers." />
      <TabLinks tabs={tabs} NavLinkComponent={NavLink} />
      <Outlet />
    </>
  )
}

function QuickActions() {
  return (
    <Can permission="countfx.manage">
      <div className="flex flex-wrap gap-2">
        <Link to={`${BASE}/entries/new`}><Button variant="secondary" icon={BookOpen}>Écriture manuelle</Button></Link>
        <Link to={`${BASE}/expenses/new`}><Button icon={Wallet}>Nouvelle dépense</Button></Link>
      </div>
    </Can>
  )
}

/* ================================================================== Tableau de bord */
export function CountFXDashboard() {
  const api = useApi()
  const { orgId } = useOrganization()
  const dashboard = useQuery({ queryKey: cfxKey(orgId, 'dashboard'), queryFn: () => api.cfxDashboard(orgId) })

  if (dashboard.isLoading) return <LoadingState />
  if (dashboard.error) return <ErrorState error={dashboard.error} onRetry={dashboard.refetch} />
  const d = dashboard.data
  const cur = d.currency
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Résultat du mois" value={formatMoney(d.month.result, cur)}
          hint={`Produits ${formatMoney(d.month.revenue, cur)} · Charges ${formatMoney(d.month.expenses, cur)}`} icon={TrendingUp} />
        <StatCard label="Résultat de l’exercice" value={formatMoney(d.year.result, cur)} hint={`Depuis le ${formatDate(d.year.date_from)}`} icon={Scale} />
        <StatCard label="Trésorerie" value={formatMoney(d.treasury_total, cur)} hint="Banque, caisse et Mobile Money" icon={Landmark} />
        <StatCard label="TVA à reverser" value={formatMoney(d.vat_due, cur)} hint="Collectée − déductible (estimation)" icon={TrendingDown} />
      </div>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-ink-500">
          {d.lock_date ? <><Lock className="mr-1 inline size-4" />Période clôturée jusqu’au {formatDate(d.lock_date)}</> : 'Aucune période clôturée.'}
          {d.drafts > 0 && <> · <Link to={`${BASE}/entries?status=draft`} className="underline">{d.drafts} brouillon(s) à valider</Link></>}
        </p>
        <QuickActions />
      </div>
      {d.unposted > 0 && <UnpostedCard />}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">Trésorerie par journal</h2>
          <ul className="divide-y divide-ink-100 text-sm dark:divide-ink-800">
            {d.treasury.map((t) => (
              <li key={t.journal} className="flex items-center justify-between py-2.5">
                <span><span className="font-medium">{t.name}</span> <span className="text-ink-400">({t.account})</span></span>
                <Amount value={t.balance} currency={cur} className={Number(t.balance) < 0 ? 'text-red-600' : 'font-semibold'} />
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Tiers</h2>
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-ink-500">Créances clients (411)</dt><dd><Amount value={d.receivables} currency={cur} /></dd></div>
            <div className="flex justify-between"><dt className="text-ink-500">Dettes fournisseurs (401)</dt><dd><Amount value={d.payables} currency={cur} /></dd></div>
          </dl>
          <Can permission="countfx.manage">
            <div className="mt-4 border-t border-ink-100 pt-4 dark:border-ink-800"><SyncBillFXButton /></div>
          </Can>
        </Card>
      </div>
    </div>
  )
}

function SyncBillFXButton() {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateCfx()
  const sync = useMutation({ mutationFn: () => api.cfxSyncBillFX(orgId), onSuccess: invalidate })
  return (
    <div className="space-y-2">
      <p className="text-sm text-ink-500">Les factures, avoirs et paiements BillFX sont comptabilisés automatiquement. En cas de doute, relancez un rattrapage (sans risque de doublon).</p>
      <Button variant="secondary" size="sm" icon={RefreshCw} loading={sync.isPending} onClick={() => sync.mutate()}>Rattraper l’historique BillFX</Button>
      {sync.data && <Alert tone="success">{sync.data.posted} écriture(s) créée(s), {sync.data.skipped} déjà présente(s), {sync.data.unposted} à traiter manuellement.</Alert>}
      {sync.error && <Alert>{sync.error.userMessage}</Alert>}
    </div>
  )
}

function UnpostedCard() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateCfx()
  const list = useQuery({ queryKey: cfxKey(orgId, 'unposted'), queryFn: () => api.cfxUnposted(orgId) })
  const resolve = useMutation({ mutationFn: (id) => api.cfxResolveUnposted(orgId, id), onSuccess: invalidate })
  return (
    <Card>
      <h2 className="mb-1 flex items-center gap-2 font-semibold"><AlertTriangle className="size-4 text-amber-500" />Opérations BillFX non comptabilisées</h2>
      <p className="mb-3 text-sm text-ink-500">Saisissez-les manuellement (écriture d’opérations diverses), puis marquez-les comme traitées.</p>
      {list.isLoading && <LoadingState />}
      {resolve.error && <Alert>{resolve.error.userMessage}</Alert>}
      <ul className="divide-y divide-ink-100 text-sm dark:divide-ink-800">
        {(list.data ?? []).map((u) => (
          <li key={u.id} className="flex flex-wrap items-center gap-3 py-2.5">
            <div className="min-w-0 flex-1">
              <p className="font-medium">
                {UNPOSTED_EVENTS[u.event_type] ?? u.event_type} {u.summary.number || u.summary.invoice_number || ''}
                {u.summary.customer_name && <span className="text-ink-500"> · {u.summary.customer_name}</span>}
              </p>
              <p className="text-xs text-ink-500">{UNPOSTED_REASONS[u.reason] ?? u.reason} · {formatDateTime(u.created_at)}</p>
            </div>
            {(u.summary.total || u.summary.amount) && (
              <span className="font-semibold">{formatMoney(u.summary.total ?? u.summary.amount, u.summary.currency ?? 'XOF')}</span>
            )}
            {can('countfx.manage') && (
              <Button size="sm" variant="secondary" icon={Check} loading={resolve.isPending && resolve.variables === u.id}
                onClick={() => resolve.mutate(u.id)}>Traité</Button>
            )}
          </li>
        ))}
      </ul>
    </Card>
  )
}

/* ================================================================== Écritures */
function PeriodFields({ period, setPeriod, onChange }) {
  const set = (field) => (e) => { setPeriod((p) => ({ ...p, [field]: e.target.value })); onChange?.() }
  return (
    <>
      <div className="w-40"><Input label="Du" type="date" value={period.from} onChange={set('from')} /></div>
      <div className="w-40"><Input label="Au" type="date" value={period.to} onChange={set('to')} /></div>
    </>
  )
}

export function EntriesPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const currency = useCurrency()
  const journals = useJournals()
  const [params] = useSearchParams()
  const [term, setTerm] = useState('')
  const [journal, setJournal] = useState('')
  const [status, setStatus] = useState(params.get('status') === 'draft' ? 'draft' : '')
  const [source, setSource] = useState('')
  const [period, setPeriod] = useState({ from: '', to: '' })
  const [page, setPage] = useState(1)
  const q = useDebouncedValue(term.trim())
  const filters = { q, journal: journal || undefined, status: status || undefined, source: source || undefined, from: period.from || undefined, to: period.to || undefined, page }
  const entries = useQuery({
    queryKey: cfxKey(orgId, 'entries', filters),
    queryFn: () => api.cfxEntries(orgId, filters),
    placeholderData: (prev) => prev,
  })
  const reset = (fn) => (e) => { fn(e.target.value); setPage(1) }

  const columns = [
    { key: 'date', header: 'Date', render: (e) => formatDate(e.date) },
    { key: 'number', header: 'Pièce', render: (e) => <Link to={entryLink(e)} className="font-medium hover:underline">{e.number || 'Brouillon'}</Link> },
    { key: 'journal', header: 'Journal', className: 'hidden sm:table-cell', render: (e) => e.journal },
    { key: 'label', header: 'Libellé', render: (e) => <span className="line-clamp-1">{e.label}</span> },
    { key: 'source', header: 'Origine', className: 'hidden lg:table-cell', render: (e) => ENTRY_SOURCES[e.source] ?? e.source },
    { key: 'total', header: 'Montant', className: 'text-right', render: (e) => <Amount value={e.total} currency={currency} /> },
    { key: 'status', header: 'Statut', render: (e) => <Badge tone={ENTRY_STATUS[e.status]?.tone}>{ENTRY_STATUS[e.status]?.label ?? e.status}</Badge> },
  ]

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1"><Input label="Rechercher" value={term} onChange={reset(setTerm)} placeholder="Libellé, pièce, référence…" /></div>
        <div className="w-40">
          <Select label="Journal" value={journal} onChange={reset(setJournal)}
            options={[{ value: '', label: 'Tous' }, ...(journals.data ?? []).map((j) => ({ value: j.code, label: `${j.code} — ${j.name}` }))]} />
        </div>
        <div className="w-36">
          <Select label="Statut" value={status} onChange={reset(setStatus)}
            options={[{ value: '', label: 'Tous' }, ...Object.entries(ENTRY_STATUS).map(([value, s]) => ({ value, label: s.label }))]} />
        </div>
        <div className="w-40">
          <Select label="Origine" value={source} onChange={reset(setSource)}
            options={[{ value: '', label: 'Toutes' }, ...Object.entries(ENTRY_SOURCES).map(([value, label]) => ({ value, label }))]} />
        </div>
        <PeriodFields period={period} setPeriod={setPeriod} onChange={() => setPage(1)} />
        <QuickActions />
      </div>
      {entries.isLoading && <LoadingState />}
      {entries.error && <ErrorState error={entries.error} onRetry={entries.refetch} />}
      {entries.data && (
        <DataTable columns={columns} rows={entries.data.results}
          empty={<EmptyState icon={BookOpen} title="Aucune écriture" description="Saisissez une dépense ou une écriture, ou modifiez les filtres." />} />
      )}
      <Pagination page={page} data={entries.data} onPage={setPage} />
    </Card>
  )
}

/** Sélecteur de compte (natif, recherche clavier par code). */
function AccountSelect({ label, value, onChange, accounts, filter, error, placeholder = 'Choisir un compte…' }) {
  const options = (filter ? accounts.filter(filter) : accounts).map((a) => ({ value: a.id, label: accountLabel(a) }))
  return <Select label={label} value={value} onChange={onChange} error={error} options={[{ value: '', label: placeholder }, ...options]} />
}

function EntryForm({ initial, onSaved }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const currency = useCurrency()
  const invalidate = useInvalidateCfx()
  const accounts = useAccounts()
  const journals = useJournals()
  const isEdit = Boolean(initial.id)
  const [form, setForm] = useState({
    journal_id: initial.journal?.id ?? '',
    date: initial.date ?? todayInput(),
    label: initial.label ?? '',
    reference: initial.reference ?? '',
  })
  const [lines, setLines] = useState(
    initial.lines?.length
      ? initial.lines.map((l) => ({
        key: l.id, account_id: l.account.id, label: l.label,
        debit: Number(l.debit) ? l.debit : '', credit: Number(l.credit) ? l.credit : '',
      }))
      : [emptyEntryLine(), emptyEntryLine()],
  )
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const update = (key, patch) => setLines((all) => all.map((l) => (l.key === key ? { ...l, ...patch } : l)))
  const balance = entryBalance(lines)
  const journalId = form.journal_id || journals.data?.find((j) => j.code === 'OD')?.id || ''

  const save = useMutation({
    mutationFn: () => {
      const data = { ...form, journal_id: journalId, lines: lines.filter((l) => !isBlankLine(l)).map(entryLineToPayload) }
      return isEdit ? api.cfxUpdateEntry(orgId, initial.id, data) : api.cfxCreateEntry(orgId, data)
    },
    onSuccess: (entry) => { invalidate(); onSaved(entry) },
  })
  const errors = save.error?.fieldErrors ?? {}
  const rawLines = save.error?.code === 'validation_error' ? save.error.details?.lines : undefined
  const lineErrors = Array.isArray(rawLines) ? rawLines : []
  const lineError = (i) => {
    const e = lineErrors[i]
    if (!e || typeof e !== 'object') return ''
    return Object.values(e).flat().join(' ')
  }

  if (accounts.isLoading || journals.isLoading) return <LoadingState />
  if (accounts.error) return <ErrorState error={accounts.error} onRetry={accounts.refetch} />
  return (
    <div className="space-y-6">
      {save.error && <Alert>{save.error.userMessage}</Alert>}
      <Card>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <Select label="Journal" value={journalId} onChange={set('journal_id')} error={errors.journal_id}
            options={(journals.data ?? []).map((j) => ({ value: j.id, label: `${j.code} — ${j.name}` }))} />
          <Input label="Date" type="date" value={form.date} onChange={set('date')} error={errors.date} />
          <Input label="Libellé" value={form.label} maxLength={200} onChange={set('label')} error={errors.label} />
          <Input label="Référence (pièce justificative)" value={form.reference} maxLength={100} onChange={set('reference')} error={errors.reference} />
        </div>
      </Card>
      <Card>
        <h2 className="mb-3 font-semibold">Lignes</h2>
        <div className="space-y-2">
          <div className="hidden grid-cols-12 gap-3 text-xs uppercase tracking-wide text-ink-400 md:grid">
            <span className="col-span-4">Compte</span><span className="col-span-3">Libellé</span>
            <span className="col-span-2 text-right">Débit</span><span className="col-span-2 text-right">Crédit</span>
          </div>
          {lines.map((line, index) => {
            const invalid = balance.invalid.includes(index)
            return (
              <div key={line.key} className={`grid gap-3 rounded-lg p-2 md:grid-cols-12 ${invalid ? 'ring-1 ring-red-300' : ''}`}>
                <div className="md:col-span-4">
                  <AccountSelect value={line.account_id} accounts={accounts.data} onChange={(e) => update(line.key, { account_id: e.target.value })} />
                </div>
                <div className="md:col-span-3"><Input value={line.label} maxLength={200} placeholder="Libellé de ligne (optionnel)" aria-label={`Libellé ligne ${index + 1}`} onChange={(e) => update(line.key, { label: e.target.value })} /></div>
                <div className="md:col-span-2"><Input type="number" min="0" step="0.01" value={line.debit} aria-label={`Débit ligne ${index + 1}`} onChange={(e) => update(line.key, { debit: e.target.value, ...(e.target.value ? { credit: '' } : {}) })} /></div>
                <div className="md:col-span-2"><Input type="number" min="0" step="0.01" value={line.credit} aria-label={`Crédit ligne ${index + 1}`} onChange={(e) => update(line.key, { credit: e.target.value, ...(e.target.value ? { debit: '' } : {}) })} /></div>
                <div className="flex items-start md:col-span-1">
                  <Button variant="ghost" size="sm" icon={Trash2} aria-label={`Supprimer la ligne ${index + 1}`} disabled={lines.length <= 2}
                    onClick={() => setLines((all) => all.filter((l) => l.key !== line.key))} />
                </div>
                {lineError(index) && <p className="text-sm text-red-600 md:col-span-12">{lineError(index)}</p>}
              </div>
            )
          })}
          <Button variant="secondary" size="sm" icon={Plus} disabled={lines.length >= 100} onClick={() => setLines((all) => [...all, emptyEntryLine()])}>Ajouter une ligne</Button>
        </div>
        <div className="mt-6 flex flex-wrap items-center justify-end gap-6 border-t border-ink-100 pt-4 text-sm dark:border-ink-800">
          <span>Total débit <strong className="tabular-nums">{formatMoney(balance.debit, currency)}</strong></span>
          <span>Total crédit <strong className="tabular-nums">{formatMoney(balance.credit, currency)}</strong></span>
          {balance.balanced
            ? <Badge tone="success">Équilibrée</Badge>
            : <Badge tone="warning">Écart {formatMoney(balance.difference, currency)}</Badge>}
        </div>
        <p className="mt-2 text-right text-xs text-ink-400">Un brouillon peut être déséquilibré ; la validation exige débit = crédit.</p>
      </Card>
      <div className="flex justify-end gap-2">
        <Link to={isEdit ? `${BASE}/entries/${initial.id}` : `${BASE}/entries`}><Button variant="secondary">Annuler</Button></Link>
        <Button loading={save.isPending} disabled={balance.invalid.length > 0 || form.label.trim().length < 2} onClick={() => save.mutate()}>
          {isEdit ? 'Enregistrer' : 'Enregistrer le brouillon'}
        </Button>
      </div>
    </div>
  )
}

const restricted = <EmptyState title="Accès restreint" description="Votre rôle ne permet pas de saisir en comptabilité." />

export function NewEntryPage() {
  const navigate = useNavigate()
  return (
    <Can permission="countfx.manage" fallback={restricted}>
      <h2 className="mb-4 text-lg font-semibold">Nouvelle écriture</h2>
      <EntryForm initial={{}} onSaved={(entry) => navigate(entryLink(entry))} />
    </Can>
  )
}

export function EditEntryPage() {
  const { entryId } = useParams()
  const api = useApi()
  const { orgId } = useOrganization()
  const navigate = useNavigate()
  const entry = useQuery({ queryKey: cfxKey(orgId, 'entry', entryId), queryFn: () => api.cfxEntry(orgId, entryId), enabled: UUID_RE.test(entryId) })
  if (!UUID_RE.test(entryId)) return <EmptyState title="Écriture introuvable" />
  if (entry.isLoading) return <LoadingState />
  if (entry.error) return <ErrorState error={entry.error} onRetry={entry.refetch} />
  if (entry.data.status !== 'draft') return <EmptyState title="Écriture validée" description="Une écriture validée est définitive : contre-passez-la pour la corriger." />
  return (
    <Can permission="countfx.manage" fallback={restricted}>
      <h2 className="mb-4 text-lg font-semibold">Modifier le brouillon</h2>
      <EntryForm initial={entry.data} onSaved={(e) => navigate(entryLink(e))} />
    </Can>
  )
}

export function EntryDetailPage() {
  const { entryId } = useParams()
  const api = useApi()
  const { orgId, can } = useOrganization()
  const currency = useCurrency()
  const navigate = useNavigate()
  const invalidate = useInvalidateCfx()
  const [dialog, setDialog] = useState(null)
  const valid = UUID_RE.test(entryId)
  const entry = useQuery({ queryKey: cfxKey(orgId, 'entry', entryId), queryFn: () => api.cfxEntry(orgId, entryId), enabled: valid })
  const post = useMutation({ mutationFn: () => api.cfxPostEntry(orgId, entryId), onSuccess: invalidate })
  const remove = useMutation({ mutationFn: () => api.cfxDeleteEntry(orgId, entryId), onSuccess: () => { invalidate(); navigate(`${BASE}/entries`) } })

  if (!valid) return <EmptyState title="Écriture introuvable" />
  if (entry.isLoading) return <LoadingState />
  if (entry.error) return <ErrorState error={entry.error} onRetry={entry.refetch} />
  const e = entry.data
  const isDraft = e.status === 'draft'
  const canReverse = e.status === 'posted' && can('countfx.reverse') && e.source !== 'billfx' && !e.reversal_of && !e.reversed_by
  const actionError = post.error || remove.error
  const unbalanced = actionError?.code === 'entry_unbalanced' && actionError.details

  return (
    <div className="space-y-6">
      <Link to={`${BASE}/entries`} className="inline-flex items-center gap-1 text-sm text-ink-500 hover:underline"><ArrowLeft className="size-4" />Écritures</Link>
      <Card>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <h2 className="text-lg font-semibold">{e.number || 'Brouillon'} — {e.label}</h2>
            <p className="text-sm text-ink-500">
              {e.journal.code} {e.journal.name} · {formatDate(e.date)}{e.reference && ` · Réf. ${e.reference}`} · {ENTRY_SOURCES[e.source] ?? e.source}
            </p>
            <p className="mt-1 text-xs text-ink-400">
              Créée par {e.created_by ? userName(e.created_by) : 'le système'} le {formatDateTime(e.created_at)}
              {e.posted_at && ` · validée le ${formatDateTime(e.posted_at)}${e.posted_by ? ` par ${userName(e.posted_by)}` : ''}`}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={ENTRY_STATUS[e.status]?.tone}>{ENTRY_STATUS[e.status]?.label}</Badge>
            {isDraft && can('countfx.manage') && (
              <>
                <Link to={`${BASE}/entries/${e.id}/edit`}><Button size="sm" variant="secondary" icon={Pencil}>Modifier</Button></Link>
                <Button size="sm" variant="ghost" icon={Trash2} onClick={() => setDialog('delete')}>Supprimer</Button>
                <Button size="sm" icon={Check} loading={post.isPending} disabled={!e.is_balanced} onClick={() => post.mutate()}>Valider</Button>
              </>
            )}
            {canReverse && <Button size="sm" variant="secondary" icon={Undo2} onClick={() => setDialog('reverse')}>Contre-passer</Button>}
          </div>
        </div>
        {actionError && (
          <div className="mt-4"><Alert>{actionError.userMessage}{unbalanced && ` (débit ${formatMoney(unbalanced.debit, currency)}, crédit ${formatMoney(unbalanced.credit, currency)})`}</Alert></div>
        )}
        {e.source === 'billfx' && <div className="mt-4"><Alert tone="info">Écriture générée par BillFX : corrigez-la dans BillFX (avoir ou annulation de paiement).</Alert></div>}
        {e.reversal_of && <p className="mt-4 text-sm">Contre-passe l’écriture <Link className="underline" to={entryLink(e.reversal_of)}>{e.reversal_of.number}</Link>.</p>}
        {e.reversed_by && <p className="mt-4 text-sm">Contre-passée par l’écriture <Link className="underline" to={entryLink(e.reversed_by)}>{e.reversed_by.number}</Link> du {formatDate(e.reversed_by.date)}.</p>}
      </Card>
      <Card>
        <DataTable rows={e.lines} columns={[
          { key: 'account', header: 'Compte', render: (l) => <span><span className="font-mono">{l.account.code}</span> {l.account.name}</span> },
          { key: 'label', header: 'Libellé', className: 'hidden md:table-cell', render: (l) => l.label || e.label },
          { key: 'debit', header: 'Débit', className: 'text-right', render: (l) => <Amount value={l.debit} currency={currency} /> },
          { key: 'credit', header: 'Crédit', className: 'text-right', render: (l) => <Amount value={l.credit} currency={currency} /> },
        ]} empty={<EmptyState title="Aucune ligne" />} />
        <p className="mt-3 text-right text-sm">
          Total <strong>{formatMoney(e.total, currency)}</strong>{' '}
          {e.is_balanced ? <Badge tone="success">Équilibrée</Badge> : <Badge tone="warning">Déséquilibrée</Badge>}
        </p>
      </Card>
      {dialog === 'delete' && (
        <Modal open onClose={() => setDialog(null)} title="Supprimer le brouillon ?"
          footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Annuler</Button><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Supprimer</Button></>}>
          <p className="text-sm">Le brouillon sera définitivement supprimé. Les écritures validées, elles, ne peuvent jamais l’être.</p>
        </Modal>
      )}
      {dialog === 'reverse' && <ReverseModal entry={e} onClose={() => setDialog(null)} onDone={(r) => { setDialog(null); navigate(entryLink(r)) }} />}
    </div>
  )
}

function ReverseModal({ entry, onClose, onDone }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateCfx()
  const [date, setDate] = useState(todayInput())
  const reverse = useMutation({ mutationFn: () => api.cfxReverseEntry(orgId, entry.id, date), onSuccess: (r) => { invalidate(); onDone(r) } })
  return (
    <Modal open onClose={onClose} title={`Contre-passer ${entry.number}`}
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={reverse.isPending} disabled={!date} onClick={() => reverse.mutate()}>Contre-passer</Button></>}>
      <div className="space-y-3">
        <p className="text-sm text-ink-600 dark:text-ink-300">Une écriture inverse (débits et crédits permutés) sera validée à la date choisie. L’écriture d’origine reste intacte : c’est la trace exigée en comptabilité.</p>
        <Input label="Date de la contre-passation" type="date" min={entry.date} value={date} onChange={(e) => setDate(e.target.value)} error={reverse.error?.fieldErrors?.date} />
        {reverse.error && <Alert>{reverse.error.userMessage}</Alert>}
      </div>
    </Modal>
  )
}

/* ================================================================== Dépense */
export function ExpensePage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const currency = useCurrency()
  const navigate = useNavigate()
  const invalidate = useInvalidateCfx()
  const accounts = useAccounts()
  const [form, setForm] = useState({ date: todayInput(), label: '', supplier: '', account_id: '', amount: '', tax_amount: '', payment_method: 'mobile_money', reference: '' })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const save = useMutation({
    mutationFn: () => api.cfxRecordExpense(orgId, { ...form, tax_amount: form.tax_amount || '0' }),
    onSuccess: (entry) => { invalidate(); navigate(entryLink(entry)) },
  })
  const errors = save.error?.fieldErrors ?? {}
  const expenseAccounts = (a) => a.account_class === 6 || a.account_class === 2

  if (accounts.isLoading) return <LoadingState />
  if (accounts.error) return <ErrorState error={accounts.error} onRetry={accounts.refetch} />
  return (
    <Can permission="countfx.manage" fallback={restricted}>
      <h2 className="mb-4 text-lg font-semibold">Nouvelle dépense</h2>
      <Card>
        <div className="grid gap-4 sm:grid-cols-2">
          {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
          <Input label="Libellé" value={form.label} maxLength={150} onChange={set('label')} error={errors.label} placeholder="Ex. Loyer de mars" />
          <Input label="Fournisseur (optionnel)" value={form.supplier} maxLength={100} onChange={set('supplier')} error={errors.supplier} />
          <AccountSelect label="Nature de la dépense" value={form.account_id} accounts={accounts.data} filter={expenseAccounts} onChange={set('account_id')} error={errors.account_id} />
          <Input label="Date" type="date" max={todayInput()} value={form.date} onChange={set('date')} error={errors.date} />
          <Input label={`Montant HT (${currency})`} type="number" min="0" step="0.01" value={form.amount} onChange={set('amount')} error={errors.amount} />
          <Input label="TVA déductible" type="number" min="0" step="0.01" value={form.tax_amount} onChange={set('tax_amount')} error={errors.tax_amount} hint="Laisser vide si aucune TVA récupérable." />
          <Select label="Règlement" value={form.payment_method} onChange={set('payment_method')} error={errors.payment_method}
            options={Object.entries(EXPENSE_METHODS).map(([value, label]) => ({ value, label }))} />
          <Input label="Référence (n° de reçu…)" value={form.reference} maxLength={100} onChange={set('reference')} error={errors.reference} />
        </div>
        <p className="mt-4 text-sm text-ink-500">La dépense est enregistrée et validée immédiatement dans le journal correspondant (caisse, banque, Mobile Money ou achats si non payée).</p>
        <div className="mt-4 flex justify-end gap-2">
          <Link to={BASE}><Button variant="secondary">Annuler</Button></Link>
          <Button loading={save.isPending} disabled={!form.account_id || !form.amount || form.label.trim().length < 2} onClick={() => save.mutate()}>Enregistrer la dépense</Button>
        </div>
      </Card>
    </Can>
  )
}

/* ================================================================== États */
function PeriodNotice({ data }) {
  return <p className="text-sm text-ink-500">Période du {formatDate(data.date_from)} au {formatDate(data.date_to)}</p>
}

export function LedgerPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const currency = useCurrency()
  const accounts = useAccounts({ activeOnly: false })
  const [params, setParams] = useSearchParams()
  const accountId = UUID_RE.test(params.get('account') ?? '') ? params.get('account') : ''
  const [period, setPeriod] = useState({ from: '', to: '' })
  const query = { from: period.from || undefined, to: period.to || undefined }
  const ledger = useQuery({
    queryKey: cfxKey(orgId, 'ledger', accountId, query),
    queryFn: () => api.cfxLedger(orgId, accountId, query),
    enabled: Boolean(accountId),
    placeholderData: (prev) => prev,
  })
  const l = ledger.data

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="min-w-64 flex-1">
          <AccountSelect label="Compte" value={accountId} accounts={accounts.data ?? []} onChange={(e) => setParams(e.target.value ? { account: e.target.value } : {})} />
        </div>
        <PeriodFields period={period} setPeriod={setPeriod} />
      </div>
      {!accountId && <EmptyState icon={BookOpen} title="Choisissez un compte" description="Le grand livre détaille les mouvements validés d’un compte et son solde progressif." />}
      {ledger.isLoading && accountId && <LoadingState />}
      {ledger.error && <ErrorState error={ledger.error} onRetry={ledger.refetch} />}
      {l && accountId && (
        <div className="space-y-3">
          <div className="flex flex-wrap justify-between gap-2">
            <PeriodNotice data={l} />
            <p className="text-sm">Solde d’ouverture <strong>{formatMoney(l.opening_balance, currency)}</strong></p>
          </div>
          {l.truncated && <Alert tone="info">Affichage limité aux premiers mouvements : réduisez la période pour tout voir.</Alert>}
          <DataTable rows={l.lines} rowKey="entry_id" columns={[
            { key: 'date', header: 'Date', render: (r) => formatDate(r.date) },
            { key: 'number', header: 'Pièce', render: (r) => <Link to={`${BASE}/entries/${r.entry_id}`} className="hover:underline">{r.journal} {r.number}</Link> },
            { key: 'label', header: 'Libellé', render: (r) => r.label },
            { key: 'debit', header: 'Débit', className: 'text-right', render: (r) => <Amount value={r.debit} currency={currency} /> },
            { key: 'credit', header: 'Crédit', className: 'text-right', render: (r) => <Amount value={r.credit} currency={currency} /> },
            { key: 'balance', header: 'Solde', className: 'text-right', render: (r) => <span className="tabular-nums">{formatMoney(r.balance, currency)}</span> },
          ]} empty={<p className="py-6 text-center text-sm text-ink-400">Aucun mouvement sur la période.</p>} />
          <dl className="ml-auto max-w-sm space-y-1 text-sm">
            <div className="flex justify-between"><dt className="text-ink-500">Total débit</dt><dd className="tabular-nums">{formatMoney(l.total_debit, currency)}</dd></div>
            <div className="flex justify-between"><dt className="text-ink-500">Total crédit</dt><dd className="tabular-nums">{formatMoney(l.total_credit, currency)}</dd></div>
            <div className="flex justify-between border-t border-ink-100 pt-1 font-semibold dark:border-ink-800"><dt>Solde de clôture</dt><dd className="tabular-nums">{formatMoney(l.closing_balance, currency)}</dd></div>
          </dl>
        </div>
      )}
    </Card>
  )
}

export function TrialBalancePage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const currency = useCurrency()
  const [period, setPeriod] = useState({ from: '', to: '' })
  const query = { from: period.from || undefined, to: period.to || undefined }
  const report = useQuery({ queryKey: cfxKey(orgId, 'trial-balance', query), queryFn: () => api.cfxTrialBalance(orgId, query), placeholderData: (prev) => prev })
  const r = report.data
  const money = (v) => <Amount value={v} currency={currency} />
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3"><PeriodFields period={period} setPeriod={setPeriod} /></div>
      {report.isLoading && <LoadingState />}
      {report.error && <ErrorState error={report.error} onRetry={report.refetch} />}
      {r && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <PeriodNotice data={r} />
            {r.balanced ? <Badge tone="success">Balance équilibrée</Badge> : <Badge tone="danger">Balance déséquilibrée</Badge>}
          </div>
          <p className="text-xs text-ink-400">Comptes de bilan (classes 1 à 5) : cumul depuis l’origine ; charges et produits (6 et 7) : mouvements de la période.</p>
          <DataTable rows={r.accounts} rowKey="account_id" columns={[
            { key: 'code', header: 'Compte', render: (a) => <Link to={`${BASE}/ledger?account=${a.account_id}`} className="hover:underline"><span className="font-mono">{a.code}</span> {a.name}</Link> },
            { key: 'debit', header: 'Mouv. débit', className: 'hidden text-right md:table-cell', render: (a) => money(a.debit) },
            { key: 'credit', header: 'Mouv. crédit', className: 'hidden text-right md:table-cell', render: (a) => money(a.credit) },
            { key: 'bd', header: 'Solde débiteur', className: 'text-right', render: (a) => money(a.balance_debit) },
            { key: 'bc', header: 'Solde créditeur', className: 'text-right', render: (a) => money(a.balance_credit) },
          ]} empty={<EmptyState icon={Scale} title="Aucun mouvement" description="Aucune écriture validée sur la période." />} />
          {r.accounts.length > 0 && (
            <div className="grid grid-cols-2 gap-2 border-t border-ink-100 pt-2 text-sm font-semibold md:grid-cols-4 dark:border-ink-800">
              <span className="hidden text-right md:block">{formatMoney(r.totals.debit, currency)}</span>
              <span className="hidden text-right md:block">{formatMoney(r.totals.credit, currency)}</span>
              <span className="text-right">{formatMoney(r.totals.balance_debit, currency)}</span>
              <span className="text-right">{formatMoney(r.totals.balance_credit, currency)}</span>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}

function StatementSection({ title, rows, total, currency }) {
  return (
    <div>
      <h3 className="mb-2 font-semibold">{title}</h3>
      {rows.length === 0 && <p className="text-sm text-ink-400">Aucun montant.</p>}
      <ul className="divide-y divide-ink-100 text-sm dark:divide-ink-800">
        {rows.map((x) => (
          <li key={x.code} className="flex justify-between py-1.5"><span><span className="font-mono">{x.code}</span> {x.name}</span><span className="tabular-nums">{formatMoney(x.amount, currency)}</span></li>
        ))}
      </ul>
      <p className="mt-2 flex justify-between border-t border-ink-100 pt-2 text-sm font-semibold dark:border-ink-800"><span>Total</span><span className="tabular-nums">{formatMoney(total, currency)}</span></p>
    </div>
  )
}

export function IncomeStatementPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const currency = useCurrency()
  const [period, setPeriod] = useState({ from: '', to: '' })
  const query = { from: period.from || undefined, to: period.to || undefined }
  const report = useQuery({ queryKey: cfxKey(orgId, 'income-statement', query), queryFn: () => api.cfxIncomeStatement(orgId, query), placeholderData: (prev) => prev })
  const r = report.data
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3"><PeriodFields period={period} setPeriod={setPeriod} /></div>
      {report.isLoading && <LoadingState />}
      {report.error && <ErrorState error={report.error} onRetry={report.refetch} />}
      {r && (
        <div className="space-y-6">
          <PeriodNotice data={r} />
          <div className="grid gap-8 md:grid-cols-2">
            <StatementSection title="Produits (classe 7)" rows={r.revenue} total={r.total_revenue} currency={currency} />
            <StatementSection title="Charges (classe 6)" rows={r.expenses} total={r.total_expenses} currency={currency} />
          </div>
          <p className={`text-right text-lg font-semibold ${Number(r.result) < 0 ? 'text-red-600' : 'text-emerald-600'}`}>
            {Number(r.result) < 0 ? 'Perte' : 'Bénéfice'} : {formatMoney(r.result, currency)}
          </p>
          <p className="text-xs text-ink-400">État indicatif, sans écritures d’inventaire (amortissements, stocks, provisions) : à faire valider par votre expert-comptable.</p>
        </div>
      )}
    </Card>
  )
}

/* ================================================================== Plan comptable */
export function AccountsPage() {
  const accounts = useAccounts({ activeOnly: false })
  const journals = useJournals()
  const [term, setTerm] = useState('')
  const [accountClass, setAccountClass] = useState('')
  const [editing, setEditing] = useState(null)
  const filtered = useMemo(() => {
    const t = term.trim().toLowerCase()
    return (accounts.data ?? []).filter((a) =>
      (!accountClass || String(a.account_class) === accountClass)
      && (!t || a.code.startsWith(t) || a.name.toLowerCase().includes(t)))
  }, [accounts.data, term, accountClass])

  return (
    <div className="space-y-6">
      <Card>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-48 flex-1"><Input label="Rechercher" value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Code ou intitulé…" /></div>
          <div className="w-56">
            <Select label="Classe" value={accountClass} onChange={(e) => setAccountClass(e.target.value)}
              options={[{ value: '', label: 'Toutes' }, ...Object.entries(ACCOUNT_CLASSES).map(([value, label]) => ({ value, label: `${value} — ${label}` }))]} />
          </div>
          <Can permission="countfx.settings"><Button icon={Plus} onClick={() => setEditing('new')}>Compte</Button></Can>
        </div>
        {accounts.isLoading && <LoadingState />}
        {accounts.error && <ErrorState error={accounts.error} onRetry={accounts.refetch} />}
        {accounts.data && (
          <DataTable rows={filtered} columns={[
            { key: 'code', header: 'Code', render: (a) => <span className="font-mono">{a.code}</span> },
            { key: 'name', header: 'Intitulé', render: (a) => <Link to={`${BASE}/ledger?account=${a.id}`} className="hover:underline">{a.name}</Link> },
            { key: 'class', header: 'Classe', className: 'hidden md:table-cell', render: (a) => ACCOUNT_CLASSES[a.account_class] },
            { key: 'status', header: 'Statut', render: (a) => (
              <span className="flex gap-1">
                {!a.is_active && <Badge>Inactif</Badge>}
                {a.is_system && <Badge tone="brand">Standard</Badge>}
              </span>
            ) },
            { key: 'actions', header: '', className: 'text-right', render: (a) => (
              <Can permission="countfx.settings"><Button size="sm" variant="ghost" icon={Pencil} aria-label={`Modifier ${a.code}`} onClick={() => setEditing(a)} /></Can>
            ) },
          ]} empty={<EmptyState title="Aucun compte" description="Modifiez la recherche." />} />
        )}
      </Card>
      <Card>
        <h2 className="mb-3 font-semibold">Journaux</h2>
        <ul className="grid gap-2 text-sm sm:grid-cols-2 lg:grid-cols-3">
          {(journals.data ?? []).map((j) => (
            <li key={j.id} className="rounded-lg p-3 ring-1 ring-ink-100 dark:ring-ink-800">
              <p className="font-medium"><span className="font-mono">{j.code}</span> — {j.name}</p>
              <p className="text-xs text-ink-500">{JOURNAL_KINDS[j.kind]}{j.treasury_account && ` · compte ${j.treasury_account.code}`}</p>
            </li>
          ))}
        </ul>
      </Card>
      {editing && <AccountModal account={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
    </div>
  )
}

function AccountModal({ account, onClose }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateCfx()
  const [form, setForm] = useState({ code: account?.code ?? '', name: account?.name ?? '', is_active: account?.is_active ?? true })
  const save = useMutation({
    mutationFn: () => (account
      ? api.cfxUpdateAccount(orgId, account.id, { name: form.name.trim(), is_active: form.is_active })
      : api.cfxCreateAccount(orgId, { code: form.code.trim(), name: form.name.trim() })),
    onSuccess: () => { invalidate(); onClose() },
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Modal open onClose={onClose} title={account ? `Compte ${account.code}` : 'Nouveau compte'}
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} disabled={form.name.trim().length < 2 || (!account && !/^[1-9][0-9]{1,9}$/.test(form.code))} onClick={() => save.mutate()}>Enregistrer</Button></>}>
      <div className="space-y-4">
        {save.error && !Object.keys(errors).length && <Alert>{save.error.userMessage}</Alert>}
        {!account && <Input label="Numéro de compte" value={form.code} inputMode="numeric" maxLength={10} onChange={(e) => setForm((f) => ({ ...f, code: e.target.value.replace(/\D/g, '') }))} error={errors.code} hint="Ex. 6052 (le premier chiffre donne la classe)." />}
        <Input label="Intitulé" value={form.name} maxLength={150} onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))} error={errors.name} />
        {account && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={form.is_active} onChange={(e) => setForm((f) => ({ ...f, is_active: e.target.checked }))} />
            Compte actif (un compte inactif ne peut plus recevoir d’écritures ; son historique est conservé)
          </label>
        )}
      </div>
    </Modal>
  )
}

/* ================================================================== Paramètres et export */
export function CountFXSettingsPage() {
  return (
    <div className="space-y-6">
      <Can permission="countfx.settings"><SettingsForm /></Can>
      <Can permission="countfx.export"><ExportCard /></Can>
    </div>
  )
}

function SettingsForm() {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateCfx()
  const settings = useQuery({ queryKey: cfxKey(orgId, 'settings'), queryFn: () => api.cfxSettings(orgId) })
  const accounts = useAccounts()
  if (settings.isLoading || accounts.isLoading) return <LoadingState />
  if (settings.error) return <ErrorState error={settings.error} onRetry={settings.refetch} />
  return <SettingsFormInner initial={settings.data} accounts={accounts.data ?? []} api={api} orgId={orgId} invalidate={invalidate} />
}

function SettingsFormInner({ initial, accounts, api, orgId, invalidate }) {
  const [form, setForm] = useState({
    lock_date: initial.lock_date ?? '',
    fiscal_year_start_month: String(initial.fiscal_year_start_month),
    sales_account_id: initial.sales_account?.id ?? '',
  })
  const save = useMutation({
    mutationFn: () => api.cfxUpdateSettings(orgId, {
      lock_date: form.lock_date || null,
      fiscal_year_start_month: Number(form.fiscal_year_start_month),
      ...(form.sales_account_id ? { sales_account_id: form.sales_account_id } : {}),
    }),
    onSuccess: invalidate,
  })
  const errors = save.error?.fieldErrors ?? {}
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  return (
    <Card>
      <h2 className="mb-4 font-semibold">Paramètres comptables</h2>
      <div className="grid gap-4 sm:grid-cols-3">
        <Input label="Clôturer jusqu’au" type="date" max={todayInput()} value={form.lock_date} onChange={set('lock_date')} error={errors.lock_date}
          hint="Plus aucune écriture ne pourra être saisie, modifiée ou contre-passée à cette date ou avant. Seul le propriétaire peut rouvrir une période." />
        <Select label="Début de l’exercice" value={form.fiscal_year_start_month} onChange={set('fiscal_year_start_month')} error={errors.fiscal_year_start_month}
          options={MONTHS.map((m, i) => ({ value: String(i + 1), label: m }))} />
        <AccountSelect label="Compte de ventes (factures BillFX)" value={form.sales_account_id} accounts={accounts} filter={(a) => a.account_class === 7}
          onChange={set('sales_account_id')} error={errors.sales_account_id} />
      </div>
      {save.error && !Object.keys(errors).length && <div className="mt-4"><Alert>{save.error.userMessage}</Alert></div>}
      {save.isSuccess && <div className="mt-4"><Alert tone="success">Paramètres enregistrés.</Alert></div>}
      <div className="mt-4 flex justify-end"><Button loading={save.isPending} onClick={() => save.mutate()}>Enregistrer</Button></div>
    </Card>
  )
}

function ExportCard() {
  const api = useApi()
  const { orgId } = useOrganization()
  const [period, setPeriod] = useState({ from: '', to: '' })
  const exportCsv = useMutation({
    mutationFn: () => api.cfxExportEntries(orgId, { from: period.from || undefined, to: period.to || undefined }),
    onSuccess: ({ blob, filename }) => saveBlob(blob, filename),
  })
  return (
    <Card>
      <h2 className="mb-1 font-semibold">Export des écritures</h2>
      <p className="mb-4 text-sm text-ink-500">Fichier CSV (séparateur « ; », format proche du FEC) des écritures validées, à transmettre à votre expert-comptable. Chaque export est tracé dans le journal d’audit.</p>
      <div className="flex flex-wrap items-end gap-3">
        <PeriodFields period={period} setPeriod={setPeriod} />
        <Button icon={Download} loading={exportCsv.isPending} onClick={() => exportCsv.mutate()}>Exporter</Button>
      </div>
      <p className="mt-2 text-xs text-ink-400">Sans dates : exercice en cours.</p>
      {exportCsv.error && <div className="mt-3"><Alert>{exportCsv.error.userMessage}</Alert></div>}
    </Card>
  )
}
