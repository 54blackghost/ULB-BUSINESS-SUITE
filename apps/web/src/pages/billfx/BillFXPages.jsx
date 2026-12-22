/**
 * BillFX — Facturation : tableau de bord, devis, factures et avoirs, paiements, catalogue, paramètres.
 *
 * Rappels de sécurité :
 * - les montants affichés après enregistrement sont ceux calculés par l'API ; l'éditeur n'affiche
 *   qu'un aperçu (lib/billing.js) et n'envoie jamais de total ;
 * - les boutons sont masqués selon les permissions pour le confort, mais c'est l'API qui décide
 *   (statut, visibilité, droits) : un bouton forcé dans le navigateur reçoit un refus ;
 * - sans billfx.view_all, l'API ne renvoie que les documents dont l'utilisateur est responsable.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  AlertTriangle,
  ArrowLeft,
  Ban,
  Check,
  Copy,
  FileText,
  Package,
  Pencil,
  Plus,
  Printer,
  Receipt,
  Send,
  Trash2,
  Wallet,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useParams, useSearchParams } from 'react-router'

import { ContactPicker } from '../../components/crm/index.jsx'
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
  Textarea,
} from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import {
  DOCUMENT_KINDS,
  DOCUMENT_STATUS,
  PAYMENT_METHODS,
  computeLine,
  computeTotals,
  documentStatus,
  documentTitle,
  emptyLine,
  lineToPayload,
  todayInput,
} from '../../lib/billing.js'
import { compact, toOptions, userName } from '../../lib/crm.js'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format.js'
import { useDebouncedValue } from '../../lib/hooks.js'

export const BASE = '/apps/billfx'
const bfxKey = (orgId, ...rest) => ['org', orgId, 'bfx', ...rest]

function useInvalidateBfx() {
  const queryClient = useQueryClient()
  const { orgId } = useOrganization()
  return () => queryClient.invalidateQueries({ queryKey: bfxKey(orgId) })
}

const docLink = (doc) => `${BASE}/documents/${doc.id}`

/* ================================================================== Layout */
export function BillFXLayout() {
  return (
    <ModuleGate modules="billfx" permission="billfx.view">
      <BillFXShell />
    </ModuleGate>
  )
}

function BillFXShell() {
  const { can } = useOrganization()
  const tabs = [
    { to: BASE, label: 'Tableau de bord', end: true },
    { to: `${BASE}/quotes`, label: 'Devis' },
    { to: `${BASE}/invoices`, label: 'Factures' },
    { to: `${BASE}/payments`, label: 'Paiements' },
    { to: `${BASE}/products`, label: 'Articles' },
    ...(can('billfx.settings') ? [{ to: `${BASE}/settings`, label: 'Paramètres' }] : []),
  ]
  return (
    <>
      <PageHeader title="BillFX" description="Devis, factures et encaissements professionnels." />
      <TabLinks tabs={tabs} NavLinkComponent={NavLink} />
      <Outlet />
    </>
  )
}

function NewDocumentButtons() {
  return (
    <Can permission="billfx.manage">
      <div className="flex flex-wrap gap-2">
        <Link to={`${BASE}/new/quote`}><Button variant="secondary" icon={FileText}>Nouveau devis</Button></Link>
        <Link to={`${BASE}/new/invoice`}><Button icon={Receipt}>Nouvelle facture</Button></Link>
      </div>
    </Can>
  )
}

/* ================================================================== Tableau de bord */
export function BillFXDashboard() {
  const api = useApi()
  const { orgId } = useOrganization()
  const stats = useQuery({ queryKey: bfxKey(orgId, 'stats'), queryFn: () => api.bfxStats(orgId) })
  const overdue = useQuery({
    queryKey: bfxKey(orgId, 'documents', { overdue: 'true' }),
    queryFn: () => api.bfxDocuments(orgId, { overdue: 'true', page_size: 5 }),
  })
  const recent = useQuery({
    queryKey: bfxKey(orgId, 'documents', { recent: true }),
    queryFn: () => api.bfxDocuments(orgId, { page_size: 8 }),
  })

  if (stats.isLoading) return <LoadingState />
  if (stats.error) return <ErrorState error={stats.error} onRetry={stats.refetch} />
  const s = stats.data
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="À encaisser" value={formatMoney(s.outstanding.amount, s.currency)} hint={`${s.outstanding.count} facture(s) ouverte(s)`} icon={Wallet} />
        <StatCard label="En retard" value={formatMoney(s.overdue.amount, s.currency)} hint={`${s.overdue.count} facture(s)`} icon={AlertTriangle} />
        <StatCard label="Facturé ce mois" value={formatMoney(s.invoiced_this_month.amount, s.currency)} hint={`${s.invoiced_this_month.count} facture(s)`} icon={Receipt} />
        <StatCard label="Encaissé ce mois" value={formatMoney(s.collected_this_month, s.currency)}
          hint={`${s.pending_quotes.count} devis en attente · ${s.drafts} brouillon(s)`} icon={Check} />
      </div>
      <div className="flex justify-end"><NewDocumentButtons /></div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <h2 className="mb-3 font-semibold">Factures en retard</h2>
          {overdue.data?.results?.length === 0 && <p className="text-sm text-ink-400">Aucune facture en retard. 👏</p>}
          <DocumentMiniList docs={overdue.data?.results} showBalance />
        </Card>
        <Card>
          <h2 className="mb-3 font-semibold">Derniers documents</h2>
          {recent.data?.results?.length === 0 && <EmptyState icon={Receipt} title="Aucun document" description="Créez votre premier devis ou votre première facture." />}
          <DocumentMiniList docs={recent.data?.results} />
        </Card>
      </div>
    </div>
  )
}

function DocumentMiniList({ docs, showBalance = false }) {
  if (!docs?.length) return null
  return (
    <ul className="divide-y divide-ink-100 dark:divide-ink-800">
      {docs.map((d) => {
        const st = documentStatus(d)
        return (
          <li key={d.id} className="flex items-center gap-3 py-2.5 text-sm">
            <div className="min-w-0 flex-1">
              <Link to={docLink(d)} className="font-medium hover:underline">{documentTitle(d)}</Link>
              <p className="truncate text-xs text-ink-500">{d.contact?.display_name} · {formatDate(d.due_date || d.issue_date || d.created_at)}</p>
            </div>
            <span className="font-semibold">{formatMoney(showBalance ? d.balance_due : d.total, d.currency)}</span>
            <Badge tone={st.tone}>{st.label}</Badge>
          </li>
        )
      })}
    </ul>
  )
}

/* ================================================================== Listes */
function DocumentsList({ kinds, title }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const [kind, setKind] = useState(kinds[0])
  const [term, setTerm] = useState('')
  const [status, setStatus] = useState('')
  const [overdue, setOverdue] = useState(false)
  const [mine, setMine] = useState(false)
  const [page, setPage] = useState(1)
  const q = useDebouncedValue(term.trim())
  const filters = { kind, q, status: status || undefined, overdue: overdue ? 'true' : undefined, owner: mine ? 'me' : undefined, page }
  const docs = useQuery({
    queryKey: bfxKey(orgId, 'documents', filters),
    queryFn: () => api.bfxDocuments(orgId, filters),
    placeholderData: (prev) => prev,
  })
  const reset = (fn) => (e) => { fn(e); setPage(1) }
  const statuses = kind === 'quote' ? ['draft', 'sent', 'accepted', 'declined']
    : kind === 'invoice' ? ['draft', 'issued', 'partially_paid', 'paid', 'cancelled'] : ['issued']

  const columns = [
    { key: 'number', header: 'Numéro', render: (d) => <Link to={docLink(d)} className="font-medium hover:underline">{d.number || 'Brouillon'}</Link> },
    { key: 'contact', header: 'Client', render: (d) => d.contact?.display_name },
    { key: 'issue_date', header: 'Date', className: 'hidden md:table-cell', render: (d) => formatDate(d.issue_date) },
    kind === 'quote'
      ? { key: 'valid_until', header: 'Validité', className: 'hidden lg:table-cell', render: (d) => formatDate(d.valid_until) }
      : { key: 'due_date', header: 'Échéance', className: 'hidden lg:table-cell', render: (d) => formatDate(d.due_date) },
    { key: 'total', header: 'Total TTC', className: 'text-right', render: (d) => formatMoney(d.total, d.currency) },
    ...(kind === 'invoice' ? [{ key: 'balance', header: 'Reste dû', className: 'hidden text-right sm:table-cell', render: (d) => formatMoney(d.balance_due, d.currency) }] : []),
    { key: 'status', header: 'Statut', render: (d) => { const st = documentStatus(d); return <Badge tone={st.tone}>{st.label}</Badge> } },
  ]

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        {kinds.length > 1 && (
          <div className="flex gap-1 pb-1">
            {kinds.map((k) => (
              <Button key={k} size="sm" variant={kind === k ? 'primary' : 'secondary'} onClick={() => { setKind(k); setStatus(''); setPage(1) }}>
                {k === 'invoice' ? 'Factures' : 'Avoirs'}
              </Button>
            ))}
          </div>
        )}
        <div className="min-w-48 flex-1">
          <Input label="Rechercher" value={term} onChange={reset((e) => setTerm(e.target.value))} placeholder="Numéro ou client…" />
        </div>
        <div className="w-48">
          <Select label="Statut" value={status} onChange={reset((e) => setStatus(e.target.value))}
            options={[{ value: '', label: 'Tous' }, ...statuses.map((v) => ({ value: v, label: DOCUMENT_STATUS[v].label }))]} />
        </div>
        {kind === 'invoice' && (
          <label className="flex items-center gap-2 pb-2 text-sm">
            <input type="checkbox" checked={overdue} onChange={reset((e) => setOverdue(e.target.checked))} /> En retard
          </label>
        )}
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={mine} onChange={reset((e) => setMine(e.target.checked))} /> Mes documents
        </label>
        {kind !== 'credit_note' && (
          <Can permission="billfx.manage">
            <Link to={`${BASE}/new/${kind}`}><Button icon={Plus}>{kind === 'quote' ? 'Devis' : 'Facture'}</Button></Link>
          </Can>
        )}
      </div>
      {docs.isLoading && <LoadingState />}
      {docs.error && <ErrorState error={docs.error} onRetry={docs.refetch} />}
      {docs.data && (
        <DataTable columns={columns} rows={docs.data.results}
          empty={<EmptyState icon={Receipt} title={`Aucun ${title}`} description="Créez un document ou modifiez les filtres." />} />
      )}
      <Pagination page={page} data={docs.data} onPage={setPage} />
    </Card>
  )
}

export const QuotesPage = () => <DocumentsList kinds={['quote']} title="devis" />
export const InvoicesPage = () => <DocumentsList kinds={['invoice', 'credit_note']} title="document" />

/* ================================================================== Éditeur (création / brouillon) */
function LinesEditor({ lines, setLines, currency, products, defaultTax, errors }) {
  const update = (key, patch) => setLines((all) => all.map((l) => (l.key === key ? { ...l, ...patch } : l)))
  const pickProduct = (key, productId) => {
    const p = products.find((x) => x.id === productId)
    update(key, p
      ? { product_id: p.id, description: p.name, unit: p.unit, unit_price: p.unit_price, tax_rate: p.tax_rate }
      : { product_id: null })
  }
  // Erreurs DRF par ligne : [{}, { quantity: ["…"] }, …] (fieldErrors les aplatirait)
  const lineErrors = Array.isArray(errors) ? errors : []
  const messages = (raw) =>
    Object.fromEntries(Object.entries(raw && typeof raw === 'object' ? raw : {}).map(([k, v]) => [k, Array.isArray(v) ? v.join(' ') : String(v)]))
  return (
    <div className="space-y-3">
      {lines.map((line, index) => {
        const preview = computeLine(line, currency)
        const err = messages(lineErrors[index])
        return (
          <div key={line.key} className="rounded-lg p-3 ring-1 ring-ink-100 dark:ring-ink-800">
            <div className="grid gap-3 md:grid-cols-12">
              {products.length > 0 && (
                <div className="md:col-span-3">
                  <Select label="Article" value={line.product_id ?? ''} onChange={(e) => pickProduct(line.key, e.target.value)}
                    options={[{ value: '', label: 'Saisie libre' }, ...products.map((p) => ({ value: p.id, label: p.name }))]} />
                </div>
              )}
              <div className={products.length > 0 ? 'md:col-span-9' : 'md:col-span-12'}>
                <Input label="Désignation" value={line.description} maxLength={500} error={err.description}
                  onChange={(e) => update(line.key, { description: e.target.value })} />
              </div>
              <div className="md:col-span-2"><Input label="Quantité" type="number" min="0" step="any" value={line.quantity} error={err.quantity} onChange={(e) => update(line.key, { quantity: e.target.value })} /></div>
              <div className="md:col-span-2"><Input label="Unité" value={line.unit} maxLength={20} placeholder="jour, pièce…" onChange={(e) => update(line.key, { unit: e.target.value })} /></div>
              <div className="md:col-span-3"><Input label="Prix unitaire HT" type="number" min="0" step="any" value={line.unit_price} error={err.unit_price} onChange={(e) => update(line.key, { unit_price: e.target.value })} /></div>
              <div className="md:col-span-2"><Input label="Remise %" type="number" min="0" max="100" step="any" value={line.discount_percent} error={err.discount_percent} onChange={(e) => update(line.key, { discount_percent: e.target.value })} /></div>
              <div className="md:col-span-2"><Input label="TVA %" type="number" min="0" max="100" step="any" value={line.tax_rate} error={err.tax_rate} onChange={(e) => update(line.key, { tax_rate: e.target.value })} /></div>
              <div className="flex items-end justify-between gap-2 md:col-span-1">
                <Button variant="ghost" size="sm" icon={Trash2} aria-label={`Supprimer la ligne ${index + 1}`} disabled={lines.length === 1}
                  onClick={() => setLines((all) => all.filter((l) => l.key !== line.key))} />
              </div>
            </div>
            <p className="mt-2 text-right text-sm text-ink-500">
              Total ligne : <span className="font-semibold text-ink-800 dark:text-ink-100">{preview ? formatMoney(preview.total, currency) : '—'}</span>
            </p>
          </div>
        )
      })}
      <Button variant="secondary" size="sm" icon={Plus} disabled={lines.length >= 100} onClick={() => setLines((all) => [...all, emptyLine(defaultTax)])}>
        Ajouter une ligne
      </Button>
    </div>
  )
}

function TotalsBox({ subtotal, taxTotal, total, currency, breakdown, preview = false }) {
  return (
    <dl className="ml-auto w-full max-w-xs space-y-1.5 text-sm">
      <div className="flex justify-between"><dt className="text-ink-500">Total HT</dt><dd>{formatMoney(subtotal, currency)}</dd></div>
      {breakdown?.map((b) => (
        <div key={b.rate} className="flex justify-between text-ink-500"><dt>TVA {b.rate} % sur {formatMoney(b.base, currency)}</dt><dd>{formatMoney(b.amount, currency)}</dd></div>
      ))}
      {!breakdown && <div className="flex justify-between"><dt className="text-ink-500">TVA</dt><dd>{formatMoney(taxTotal, currency)}</dd></div>}
      <div className="flex justify-between border-t border-ink-100 pt-1.5 text-base font-semibold dark:border-ink-800">
        <dt>Total TTC</dt><dd>{formatMoney(total, currency)}</dd>
      </div>
      {preview && <p className="text-xs text-ink-400">Aperçu : le montant définitif est calculé par le serveur à l'enregistrement.</p>}
    </dl>
  )
}

function DocumentForm({ kind, initial, onSaved }) {
  const api = useApi()
  const { orgId, organization, can } = useOrganization()
  const invalidate = useInvalidateBfx()
  const settings = useQuery({ queryKey: bfxKey(orgId, 'settings'), queryFn: () => api.bfxSettings(orgId) })
  const products = useQuery({ queryKey: bfxKey(orgId, 'products', 'active'), queryFn: () => api.bfxProducts(orgId, { page_size: 100 }) })
  const members = useQuery({ queryKey: bfxKey(orgId, 'members'), queryFn: () => api.bfxMembers(orgId), enabled: can('billfx.view_all') })
  const defaultTax = settings.data?.default_tax_rate ?? '0'

  const [contact, setContact] = useState(initial.contact ?? null)
  const [form, setForm] = useState({
    currency: initial.currency ?? organization?.default_currency ?? 'XOF',
    issue_date: initial.issue_date ?? '',
    valid_until: initial.valid_until ?? '',
    due_date: initial.due_date ?? '',
    owner_id: initial.owner?.id ?? '',
    notes: initial.notes ?? null, // null = valeurs par défaut des paramètres
    terms: initial.terms ?? null,
  })
  const [lines, setLines] = useState(
    initial.lines?.length
      ? initial.lines.map((l) => ({ ...l, key: l.id ?? crypto.randomUUID(), product_id: l.product_id ?? null }))
      : [emptyLine(initial.defaultTax ?? '18')],
  )
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const notes = form.notes ?? settings.data?.default_notes ?? ''
  const terms = form.terms ?? settings.data?.default_terms ?? ''
  const totals = computeTotals(lines, form.currency)
  const isEdit = Boolean(initial.id)

  const save = useMutation({
    mutationFn: () => {
      const data = {
        contact_id: contact?.id,
        currency: form.currency,
        notes,
        terms,
        lines: lines.map(lineToPayload),
        ...(kind === 'quote'
          ? { valid_until: form.valid_until || null, ...(form.issue_date ? { issue_date: form.issue_date } : {}) }
          : { due_date: form.due_date || null }),
        ...(can('billfx.view_all') && form.owner_id ? { owner_id: form.owner_id } : {}),
      }
      if (isEdit) return api.bfxUpdateDocument(orgId, initial.id, data)
      return api.bfxCreateDocument(orgId, compact({ ...data, kind, source_reference: initial.source_reference }))
    },
    onSuccess: (doc) => { invalidate(); onSaved(doc) },
  })
  const errors = save.error?.fieldErrors ?? {}
  const rawLines = save.error?.code === 'validation_error' ? save.error.details?.lines : undefined
  const linesMessage = Array.isArray(rawLines) && rawLines.every((x) => typeof x === 'string') ? rawLines.join(' ') : ''

  return (
    <div className="space-y-6">
      {save.error && <Alert>{save.error.userMessage}{linesMessage && ` ${linesMessage}`}</Alert>}
      <Card>
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          <div className="sm:col-span-2"><ContactPicker label="Client" value={contact} onChange={setContact} error={errors.contact_id} /></div>
          <Input label="Devise" value={form.currency} maxLength={3} error={errors.currency}
            onChange={(e) => setForm((f) => ({ ...f, currency: e.target.value.toUpperCase() }))} />
          {can('billfx.view_all') && (
            <Select label="Responsable" value={form.owner_id} onChange={set('owner_id')}
              options={[{ value: '', label: isEdit ? '—' : 'Moi' }, ...(members.data ?? []).map((m) => ({ value: m.id, label: userName(m) }))]} />
          )}
          {kind === 'quote' ? (
            <>
              <Input label="Date du devis" type="date" value={form.issue_date} onChange={set('issue_date')} error={errors.issue_date} />
              <Input label="Valable jusqu'au" type="date" value={form.valid_until} onChange={set('valid_until')} error={errors.valid_until}
                hint={form.valid_until ? undefined : `Par défaut : ${settings.data?.quote_validity_days ?? 30} jours`} />
            </>
          ) : (
            <Input label="Échéance" type="date" min={todayInput()} value={form.due_date} onChange={set('due_date')} error={errors.due_date}
              hint={form.due_date ? undefined : `Par défaut : ${settings.data?.payment_terms_days ?? 30} jours après émission`} />
          )}
        </div>
      </Card>
      <Card>
        <h2 className="mb-3 font-semibold">Lignes</h2>
        <LinesEditor lines={lines} setLines={setLines} currency={form.currency} products={products.data?.results ?? []} defaultTax={defaultTax} errors={rawLines} />
        <div className="mt-6">
          {totals ? <TotalsBox subtotal={totals.subtotal} taxTotal={totals.tax_total} total={totals.total} currency={form.currency} preview />
            : <p className="text-right text-sm text-ink-400">Complétez les lignes pour voir le total.</p>}
        </div>
      </Card>
      <Card>
        <div className="grid gap-4 md:grid-cols-2">
          <Textarea label="Notes (visibles par le client)" value={notes} maxLength={2000} onChange={(e) => setForm((f) => ({ ...f, notes: e.target.value }))} />
          <Textarea label="Conditions" value={terms} maxLength={2000} onChange={(e) => setForm((f) => ({ ...f, terms: e.target.value }))}
            placeholder="Ex. Paiement à 30 jours par virement ou Mobile Money." />
        </div>
      </Card>
      <div className="flex justify-end gap-2">
        <Link to={isEdit ? `${BASE}/documents/${initial.id}` : (kind === 'quote' ? `${BASE}/quotes` : `${BASE}/invoices`)}>
          <Button variant="secondary">Annuler</Button>
        </Link>
        <Button loading={save.isPending} disabled={!contact || !totals} onClick={() => save.mutate()}>
          {isEdit ? 'Enregistrer' : 'Créer le brouillon'}
        </Button>
      </div>
    </div>
  )
}

/** /apps/billfx/new/:kind[?contact=<id>&lead=<id>] — pré-remplissage depuis un contact ou RelanceFX. */
export function NewDocumentPage() {
  const { kind } = useParams()
  const [params] = useSearchParams()
  const api = useApi()
  const { orgId } = useOrganization()
  const navigate = useNavigate()
  const contactId = params.get('contact')
  const lead = params.get('lead')
  const uuid = /^[0-9a-f-]{36}$/i
  const contact = useQuery({
    queryKey: ['org', orgId, 'contacts', contactId],
    queryFn: () => api.contact(orgId, contactId),
    enabled: Boolean(contactId && uuid.test(contactId)),
  })
  const settings = useQuery({ queryKey: bfxKey(orgId, 'settings'), queryFn: () => api.bfxSettings(orgId) })

  if (!['quote', 'invoice'].includes(kind)) return <EmptyState title="Type de document inconnu" />
  if (contact.isLoading || settings.isLoading) return <LoadingState />
  return (
    <Can permission="billfx.manage" fallback={<EmptyState title="Accès restreint" description="Votre rôle ne permet pas de créer des documents." />}>
      <h2 className="mb-4 text-lg font-semibold">{kind === 'quote' ? 'Nouveau devis' : 'Nouvelle facture (brouillon)'}</h2>
      <DocumentForm
        kind={kind}
        initial={{
          contact: contact.data ?? null,
          source_reference: lead && uuid.test(lead) ? lead : undefined,
          defaultTax: settings.data?.default_tax_rate,
        }}
        onSaved={(doc) => navigate(docLink(doc))}
      />
    </Can>
  )
}

export function EditDocumentPage() {
  const { documentId } = useParams()
  const api = useApi()
  const { orgId } = useOrganization()
  const navigate = useNavigate()
  const doc = useQuery({ queryKey: bfxKey(orgId, 'document', documentId), queryFn: () => api.bfxDocument(orgId, documentId) })
  if (doc.isLoading) return <LoadingState />
  if (doc.error) return <ErrorState error={doc.error} onRetry={doc.refetch} />
  if (doc.data.status !== 'draft') {
    return <EmptyState title="Document verrouillé" description="Seul un brouillon peut être modifié. Dupliquez-le pour repartir d'une copie." />
  }
  return (
    <>
      <h2 className="mb-4 text-lg font-semibold">Modifier — {documentTitle(doc.data)}</h2>
      <DocumentForm kind={doc.data.kind} initial={doc.data} onSaved={() => navigate(docLink(doc.data))} />
    </>
  )
}

/* ================================================================== Fiche document */
function ReasonModal({ title, label, confirmLabel, onConfirm, onClose, loading, error, children }) {
  const [reason, setReason] = useState('')
  return (
    <Modal open onClose={onClose} title={title}
      footer={<><Button variant="secondary" onClick={onClose}>Retour</Button><Button variant="danger" loading={loading} disabled={reason.trim().length < 3} onClick={() => onConfirm(reason.trim())}>{confirmLabel}</Button></>}>
      <div className="space-y-3">
        {children}
        {error && <Alert>{error.userMessage}</Alert>}
        <Textarea label={label} value={reason} onChange={(e) => setReason(e.target.value)} maxLength={300} rows={2} />
      </div>
    </Modal>
  )
}

function PaymentModal({ doc, onClose }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateBfx()
  const [form, setForm] = useState({ amount: doc.balance_due, method: 'mobile_money', paid_on: todayInput(), reference: '', notes: '' })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const save = useMutation({ mutationFn: () => api.bfxRecordPayment(orgId, doc.id, form), onSuccess: () => { invalidate(); onClose() } })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Modal open onClose={onClose} title={`Paiement — ${doc.number}`}
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} onClick={() => save.mutate()}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <Input label="Montant" type="number" min="0" step="any" value={form.amount} onChange={set('amount')} error={errors.amount}
          hint={`Reste dû : ${formatMoney(doc.balance_due, doc.currency)}`} />
        <Select label="Moyen" value={form.method} onChange={set('method')} options={toOptions(PAYMENT_METHODS)} />
        <Input label="Date" type="date" max={todayInput()} value={form.paid_on} onChange={set('paid_on')} error={errors.paid_on} />
        <Input label="Référence" value={form.reference} onChange={set('reference')} maxLength={100} placeholder="N° de transaction…" />
        <div className="sm:col-span-2"><Input label="Note" value={form.notes} onChange={set('notes')} maxLength={500} /></div>
      </div>
    </Modal>
  )
}

function PaymentsCard({ doc }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateBfx()
  const [voiding, setVoiding] = useState(null)
  const payments = useQuery({ queryKey: bfxKey(orgId, 'doc-payments', doc.id), queryFn: () => api.bfxDocumentPayments(orgId, doc.id) })
  const voidPayment = useMutation({
    mutationFn: ({ id, reason }) => api.bfxVoidPayment(orgId, id, reason),
    onSuccess: () => { invalidate(); setVoiding(null) },
  })
  return (
    <Card>
      <h2 className="mb-2 font-semibold">Paiements</h2>
      {payments.data?.length === 0 && <p className="text-sm text-ink-400">Aucun paiement enregistré.</p>}
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {payments.data?.map((p) => (
          <li key={p.id} className="flex items-center gap-3 py-2.5 text-sm">
            <div className="min-w-0 flex-1">
              <p className={`font-medium ${p.voided_at ? 'text-ink-400 line-through' : ''}`}>
                {formatMoney(p.amount, doc.currency)} · {PAYMENT_METHODS[p.method]}
              </p>
              <p className="truncate text-xs text-ink-500">
                {formatDate(p.paid_on)}{p.reference && ` · ${p.reference}`} · {userName(p.recorded_by)}
                {p.voided_at && ` · annulé : ${p.void_reason}`}
              </p>
            </div>
            {!p.voided_at && can('billfx.payments') && (
              <Button size="sm" variant="ghost" icon={X} onClick={() => setVoiding(p)}>Annuler</Button>
            )}
          </li>
        ))}
      </ul>
      {voiding && (
        <ReasonModal title="Annuler ce paiement" label="Motif (obligatoire, conservé dans l'historique)" confirmLabel="Annuler le paiement"
          loading={voidPayment.isPending} error={voidPayment.error} onClose={() => setVoiding(null)}
          onConfirm={(reason) => voidPayment.mutate({ id: voiding.id, reason })}>
          <p className="text-sm text-ink-500">Le paiement de {formatMoney(voiding.amount, doc.currency)} restera visible, barré, et le reste dû sera recalculé.</p>
        </ReasonModal>
      )}
    </Card>
  )
}

function DocumentActions({ doc }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const navigate = useNavigate()
  const invalidate = useInvalidateBfx()
  const [paying, setPaying] = useState(false)
  const [cancelling, setCancelling] = useState(false)
  const action = useMutation({
    mutationFn: (name) => api.bfxDocumentAction(orgId, doc.id, name),
    onSuccess: (result) => { invalidate(); if (result.id !== doc.id) navigate(docLink(result)) },
  })
  const remove = useMutation({
    mutationFn: () => api.bfxDeleteDocument(orgId, doc.id),
    onSuccess: () => { invalidate(); navigate(doc.kind === 'quote' ? `${BASE}/quotes` : `${BASE}/invoices`) },
  })
  const cancel = useMutation({
    mutationFn: (reason) => api.bfxCancel(orgId, doc.id, reason),
    onSuccess: (creditNote) => { invalidate(); setCancelling(false); navigate(docLink(creditNote)) },
  })
  const manage = can('billfx.manage')
  const run = (name) => () => action.mutate(name)
  const isQuote = doc.kind === 'quote'
  const isInvoice = doc.kind === 'invoice'
  const converted = doc.derived_documents?.some((d) => d.kind === 'invoice')

  return (
    <>
      <div className="flex flex-wrap gap-2">
        {manage && doc.status === 'draft' && (
          <Link to={`${docLink(doc)}/edit`}><Button variant="secondary" icon={Pencil}>Modifier</Button></Link>
        )}
        {manage && isQuote && doc.status === 'draft' && <Button icon={Send} loading={action.isPending} onClick={run('send')}>Marquer envoyé</Button>}
        {manage && isQuote && ['draft', 'sent'].includes(doc.status) && (
          <>
            <Button variant="secondary" icon={Check} onClick={run('accept')}>Accepté</Button>
            <Button variant="secondary" icon={X} onClick={run('decline')}>Refusé</Button>
          </>
        )}
        {manage && isQuote && ['draft', 'sent', 'accepted'].includes(doc.status) && !converted && (
          <Button icon={Receipt} loading={action.isPending} onClick={run('convert')}>Convertir en facture</Button>
        )}
        {manage && isInvoice && doc.status === 'draft' && (
          <Button icon={Send} loading={action.isPending}
            onClick={() => window.confirm('Émettre la facture ? Elle recevra son numéro définitif et ne pourra plus être modifiée.') && action.mutate('issue')}>
            Émettre
          </Button>
        )}
        {isInvoice && ['issued', 'partially_paid'].includes(doc.status) && can('billfx.payments') && (
          <Button icon={Wallet} onClick={() => setPaying(true)}>Enregistrer un paiement</Button>
        )}
        {isInvoice && doc.status === 'issued' && Number(doc.amount_paid) === 0 && can('billfx.cancel') && (
          <Button variant="secondary" icon={Ban} onClick={() => setCancelling(true)}>Annuler (avoir)</Button>
        )}
        {doc.status !== 'draft' && (
          <a href={`${docLink(doc)}/print`} target="_blank" rel="noopener noreferrer"><Button variant="secondary" icon={Printer}>Imprimer / PDF</Button></a>
        )}
        {manage && doc.kind !== 'credit_note' && <Button variant="ghost" icon={Copy} loading={action.isPending} onClick={run('duplicate')}>Dupliquer</Button>}
        {manage && doc.status === 'draft' && (
          <Button variant="ghost" icon={Trash2} loading={remove.isPending}
            onClick={() => window.confirm('Supprimer ce brouillon ?') && remove.mutate()}>Supprimer</Button>
        )}
      </div>
      {(action.error || remove.error) && <div className="mt-3"><Alert>{(action.error || remove.error).userMessage}</Alert></div>}
      {paying && <PaymentModal doc={doc} onClose={() => setPaying(false)} />}
      {cancelling && (
        <ReasonModal title={`Annuler la facture ${doc.number}`} label="Motif de l'annulation" confirmLabel="Émettre l'avoir"
          loading={cancel.isPending} error={cancel.error} onClose={() => setCancelling(false)} onConfirm={(reason) => cancel.mutate(reason)}>
          <p className="text-sm text-ink-500">
            Une facture émise ne se supprime pas : un <strong>avoir</strong> du même montant sera émis et la facture passera « Annulée ».
          </p>
        </ReasonModal>
      )}
    </>
  )
}

export function DocumentDetailPage() {
  const { documentId } = useParams()
  const api = useApi()
  const { orgId } = useOrganization()
  const doc = useQuery({ queryKey: bfxKey(orgId, 'document', documentId), queryFn: () => api.bfxDocument(orgId, documentId) })

  if (doc.isLoading) return <LoadingState />
  if (doc.error) return <ErrorState error={doc.error} onRetry={doc.refetch} />
  const d = doc.data
  const st = documentStatus(d)
  const back = d.kind === 'quote' ? `${BASE}/quotes` : `${BASE}/invoices`
  const relatedLabel = d.kind === 'credit_note' ? 'Facture annulée' : 'Devis d’origine'

  return (
    <>
      <Link to={back} className="mb-4 inline-flex items-center gap-1 text-sm text-ink-500 hover:text-ink-800 dark:hover:text-ink-200">
        <ArrowLeft className="size-4" /> {d.kind === 'quote' ? 'Devis' : 'Factures'}
      </Link>
      <Card className="mb-6">
        <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2">
              <h2 className="text-xl font-semibold">{documentTitle(d)}</h2>
              <Badge tone={st.tone}>{st.label}</Badge>
            </div>
            <p className="mt-1 text-2xl font-semibold tracking-tight">{formatMoney(d.total, d.currency)}</p>
            {d.kind === 'invoice' && !['draft', 'cancelled'].includes(d.status) && (
              <p className="text-sm text-ink-500">Payé : {formatMoney(d.amount_paid, d.currency)} · Reste dû : <strong>{formatMoney(d.balance_due, d.currency)}</strong></p>
            )}
            {d.status === 'cancelled' && <p className="text-sm text-ink-500">Motif : {d.cancel_reason}</p>}
          </div>
        </div>
        <DocumentActions doc={d} />
        {d.kind === 'invoice' && d.status === 'draft' && (
          <p className="mt-3 text-xs text-ink-400">Brouillon : le numéro définitif est attribué à l'émission (numérotation continue, sans trou).</p>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <h2 className="mb-1 font-semibold">
              <Link to={`/contacts/${d.contact.id}`} className="hover:underline">{d.customer?.name}</Link>
            </h2>
            <p className="whitespace-pre-line text-sm text-ink-500">
              {[d.customer?.company_name, d.customer?.address, d.customer?.city, d.customer?.email, d.customer?.phone].filter(Boolean).join('\n')}
            </p>
          </Card>
          <Card>
            <dl className="space-y-2 text-sm">
              {[
                ['Date', formatDate(d.issue_date)],
                ...(d.kind === 'quote' ? [['Valable jusqu’au', formatDate(d.valid_until)]] : []),
                ...(d.kind === 'invoice' ? [['Échéance', formatDate(d.due_date)]] : []),
                ['Responsable', userName(d.owner)],
                ['Créé le', formatDateTime(d.created_at)],
                ...(d.sent_at ? [['Envoyé le', formatDateTime(d.sent_at)]] : []),
                ...(d.issued_at ? [['Émis le', formatDateTime(d.issued_at)]] : []),
                ...(d.paid_at ? [['Payé le', formatDateTime(d.paid_at)]] : []),
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4"><dt className="text-ink-400">{k}</dt><dd className="text-right">{v}</dd></div>
              ))}
            </dl>
            {d.related_document && (
              <p className="mt-3 text-sm">{relatedLabel} : <Link to={docLink(d.related_document)} className="text-brand-700 hover:underline">{d.related_document.number || 'brouillon'}</Link></p>
            )}
            {d.derived_documents?.map((x) => (
              <p key={x.id} className="mt-1 text-sm">{DOCUMENT_KINDS[x.kind]} : <Link to={docLink(x)} className="text-brand-700 hover:underline">{x.number || 'brouillon'}</Link></p>
            ))}
            {d.source === 'relancefx' && d.source_reference && (
              <Link to={`/apps/relancefx/leads/${d.source_reference}`} className="mt-3 inline-block text-sm text-brand-700 hover:underline">
                Voir l'opportunité RelanceFX →
              </Link>
            )}
          </Card>
          {d.kind === 'invoice' && d.status !== 'draft' && <PaymentsCard doc={d} />}
        </div>
        <div className="space-y-6 lg:col-span-2">
          <Card>
            <DataTable
              rows={d.lines}
              columns={[
                { key: 'description', header: 'Désignation' },
                { key: 'quantity', header: 'Qté', className: 'text-right', render: (l) => `${Number(l.quantity).toLocaleString('fr-FR')} ${l.unit}` },
                { key: 'unit_price', header: 'P.U. HT', className: 'text-right', render: (l) => formatMoney(l.unit_price, d.currency) },
                { key: 'discount', header: 'Remise', className: 'hidden text-right md:table-cell', render: (l) => (Number(l.discount_percent) ? `${Number(l.discount_percent)} %` : '—') },
                { key: 'tax', header: 'TVA', className: 'hidden text-right md:table-cell', render: (l) => `${Number(l.tax_rate)} %` },
                { key: 'total', header: 'Total HT', className: 'text-right', render: (l) => formatMoney(l.subtotal, d.currency) },
              ]}
            />
            <div className="mt-4">
              <TotalsBox subtotal={d.subtotal} taxTotal={d.tax_total} total={d.total} currency={d.currency} breakdown={d.tax_breakdown} />
            </div>
          </Card>
          {(d.notes || d.terms) && (
            <Card>
              {d.notes && <><h3 className="text-sm font-semibold">Notes</h3><p className="mb-3 whitespace-pre-wrap text-sm text-ink-600 dark:text-ink-300">{d.notes}</p></>}
              {d.terms && <><h3 className="text-sm font-semibold">Conditions</h3><p className="whitespace-pre-wrap text-sm text-ink-600 dark:text-ink-300">{d.terms}</p></>}
            </Card>
          )}
        </div>
      </div>
    </>
  )
}

/* ================================================================== Paiements */
export function PaymentsPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const [method, setMethod] = useState('')
  const [voided, setVoided] = useState(false)
  const [page, setPage] = useState(1)
  const filters = { method: method || undefined, voided: voided ? 'true' : undefined, page }
  const payments = useQuery({
    queryKey: bfxKey(orgId, 'payments', filters),
    queryFn: () => api.bfxPayments(orgId, filters),
    placeholderData: (prev) => prev,
  })
  const columns = [
    { key: 'paid_on', header: 'Date', render: (p) => formatDate(p.paid_on) },
    { key: 'invoice', header: 'Facture', render: (p) => <Link to={`${BASE}/documents/${p.invoice.id}`} className="font-medium hover:underline">{p.invoice.number}</Link> },
    { key: 'client', header: 'Client', className: 'hidden md:table-cell', render: (p) => p.invoice.contact_name },
    { key: 'method', header: 'Moyen', render: (p) => PAYMENT_METHODS[p.method] },
    { key: 'reference', header: 'Référence', className: 'hidden lg:table-cell', render: (p) => p.reference || '—' },
    { key: 'amount', header: 'Montant', className: 'text-right', render: (p) => <span className={p.voided_at ? 'text-ink-400 line-through' : ''}>{formatMoney(p.amount, p.invoice.currency)}</span> },
  ]
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-52">
          <Select label="Moyen de paiement" value={method} onChange={(e) => { setMethod(e.target.value); setPage(1) }}
            options={[{ value: '', label: 'Tous' }, ...toOptions(PAYMENT_METHODS)]} />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={voided} onChange={(e) => { setVoided(e.target.checked); setPage(1) }} /> Inclure les paiements annulés
        </label>
      </div>
      {payments.isLoading && <LoadingState />}
      {payments.error && <ErrorState error={payments.error} onRetry={payments.refetch} />}
      {payments.data && (
        <DataTable columns={columns} rows={payments.data.results}
          empty={<EmptyState icon={Wallet} title="Aucun paiement" description="Les encaissements enregistrés sur vos factures apparaîtront ici." />} />
      )}
      <Pagination page={page} data={payments.data} onPage={setPage} />
    </Card>
  )
}

/* ================================================================== Catalogue */
function ProductModal({ product, defaultTax, onClose }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateBfx()
  const [form, setForm] = useState({
    name: product?.name ?? '',
    description: product?.description ?? '',
    unit: product?.unit ?? '',
    unit_price: product?.unit_price ?? '',
    tax_rate: product?.tax_rate ?? defaultTax ?? '18',
  })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const save = useMutation({
    mutationFn: () => (product ? api.bfxUpdateProduct(orgId, product.id, form) : api.bfxCreateProduct(orgId, form)),
    onSuccess: () => { invalidate(); onClose() },
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Modal open onClose={onClose} title={product ? 'Modifier l’article' : 'Nouvel article'}
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} disabled={!form.name.trim() || form.unit_price === ''} onClick={() => save.mutate()}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <div className="sm:col-span-2"><Input label="Nom" value={form.name} onChange={set('name')} maxLength={200} error={errors.name} /></div>
        <Input label="Prix unitaire HT" type="number" min="0" step="any" value={form.unit_price} onChange={set('unit_price')} error={errors.unit_price} />
        <Input label="TVA %" type="number" min="0" max="100" step="any" value={form.tax_rate} onChange={set('tax_rate')} error={errors.tax_rate} />
        <Input label="Unité" value={form.unit} onChange={set('unit')} maxLength={20} placeholder="heure, pièce, mois…" />
        <div className="sm:col-span-2"><Textarea label="Description" value={form.description} onChange={set('description')} maxLength={1000} rows={2} /></div>
      </div>
    </Modal>
  )
}

export function ProductsPage() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateBfx()
  const [term, setTerm] = useState('')
  const [archived, setArchived] = useState(false)
  const [page, setPage] = useState(1)
  const [editing, setEditing] = useState(null) // null | 'new' | produit
  const q = useDebouncedValue(term.trim())
  const filters = { q, archived: archived ? 'true' : undefined, page }
  const products = useQuery({ queryKey: bfxKey(orgId, 'products', filters), queryFn: () => api.bfxProducts(orgId, filters), placeholderData: (prev) => prev })
  const settings = useQuery({ queryKey: bfxKey(orgId, 'settings'), queryFn: () => api.bfxSettings(orgId) })
  const toggle = useMutation({ mutationFn: (p) => api.bfxUpdateProduct(orgId, p.id, { is_archived: !p.is_archived }), onSuccess: invalidate })
  const columns = [
    { key: 'name', header: 'Article', render: (p) => <><p className="font-medium">{p.name}</p>{p.description && <p className="truncate text-xs text-ink-500">{p.description}</p>}</> },
    { key: 'unit', header: 'Unité', className: 'hidden md:table-cell', render: (p) => p.unit || '—' },
    { key: 'tax', header: 'TVA', className: 'hidden text-right md:table-cell', render: (p) => `${Number(p.tax_rate)} %` },
    { key: 'price', header: 'Prix HT', className: 'text-right', render: (p) => formatMoney(p.unit_price) },
    ...(can('billfx.manage') ? [{
      key: 'actions', header: '', className: 'text-right', render: (p) => (
        <div className="flex justify-end gap-1">
          <Button size="sm" variant="ghost" icon={Pencil} aria-label={`Modifier ${p.name}`} onClick={() => setEditing(p)} />
          <Button size="sm" variant="ghost" onClick={() => toggle.mutate(p)}>{p.is_archived ? 'Restaurer' : 'Archiver'}</Button>
        </div>
      ),
    }] : []),
  ]
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1"><Input label="Rechercher" value={term} onChange={(e) => { setTerm(e.target.value); setPage(1) }} placeholder="Nom ou description…" /></div>
        <label className="flex items-center gap-2 pb-2 text-sm">
          <input type="checkbox" checked={archived} onChange={(e) => { setArchived(e.target.checked); setPage(1) }} /> Archivés
        </label>
        <Can permission="billfx.manage"><Button icon={Plus} onClick={() => setEditing('new')}>Article</Button></Can>
      </div>
      {toggle.error && <Alert>{toggle.error.userMessage}</Alert>}
      {products.isLoading && <LoadingState />}
      {products.error && <ErrorState error={products.error} onRetry={products.refetch} />}
      {products.data && (
        <DataTable columns={columns} rows={products.data.results}
          empty={<EmptyState icon={Package} title="Catalogue vide" description="Enregistrez vos produits et prestations pour remplir vos devis en un clic." />} />
      )}
      <Pagination page={page} data={products.data} onPage={setPage} />
      {editing && <ProductModal product={editing === 'new' ? null : editing} defaultTax={settings.data?.default_tax_rate} onClose={() => setEditing(null)} />}
    </Card>
  )
}

/* ================================================================== Paramètres */
function SettingsForm({ initial }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateBfx()
  const [form, setForm] = useState(initial)
  const [saved, setSaved] = useState(false)
  const set = (field) => (e) => { setSaved(false); setForm((f) => ({ ...f, [field]: e.target.value })) }
  const setUpper = (field) => (e) => { setSaved(false); setForm((f) => ({ ...f, [field]: e.target.value.toUpperCase() })) }
  const save = useMutation({
    mutationFn: () => api.bfxUpdateSettings(orgId, {
      ...form,
      payment_terms_days: Number(form.payment_terms_days),
      quote_validity_days: Number(form.quote_validity_days),
    }),
    onSuccess: () => { invalidate(); setSaved(true) },
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <form className="space-y-6" onSubmit={(e) => { e.preventDefault(); save.mutate() }}>
      {save.error && <Alert>{save.error.userMessage}{errors.non_field_errors ? ` ${errors.non_field_errors}` : ''}</Alert>}
      {saved && <Alert tone="success">Paramètres enregistrés.</Alert>}
      <Card>
        <h2 className="mb-1 font-semibold">Numérotation</h2>
        <p className="mb-4 text-sm text-ink-500">Format : PRÉFIXE-ANNÉE-00001. Les factures et avoirs sont numérotés sans trou, à l'émission.</p>
        <div className="grid gap-4 sm:grid-cols-3">
          <Input label="Préfixe des devis" value={form.quote_prefix} onChange={setUpper('quote_prefix')} maxLength={10} error={errors.quote_prefix} />
          <Input label="Préfixe des factures" value={form.invoice_prefix} onChange={setUpper('invoice_prefix')} maxLength={10} error={errors.invoice_prefix} />
          <Input label="Préfixe des avoirs" value={form.credit_note_prefix} onChange={setUpper('credit_note_prefix')} maxLength={10} error={errors.credit_note_prefix} />
        </div>
      </Card>
      <Card>
        <h2 className="mb-4 font-semibold">Valeurs par défaut</h2>
        <div className="grid gap-4 sm:grid-cols-3">
          <Input label="TVA par défaut %" type="number" min="0" max="100" step="any" value={form.default_tax_rate} onChange={set('default_tax_rate')} error={errors.default_tax_rate} />
          <Input label="Délai de paiement (jours)" type="number" min="0" max="365" value={form.payment_terms_days} onChange={set('payment_terms_days')} error={errors.payment_terms_days} />
          <Input label="Validité des devis (jours)" type="number" min="1" max="365" value={form.quote_validity_days} onChange={set('quote_validity_days')} error={errors.quote_validity_days} />
        </div>
        <div className="mt-4 grid gap-4 md:grid-cols-2">
          <Textarea label="Notes par défaut" value={form.default_notes} onChange={set('default_notes')} maxLength={2000} />
          <Textarea label="Conditions par défaut" value={form.default_terms} onChange={set('default_terms')} maxLength={2000} />
        </div>
      </Card>
      <Card>
        <h2 className="mb-1 font-semibold">Mentions légales</h2>
        <p className="mb-4 text-sm text-ink-500">Reprises sur chaque document. Le nom, l'adresse et le logo viennent des paramètres de l'organisation.</p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label="RCCM / immatriculation" value={form.company_registration} onChange={set('company_registration')} maxLength={100} />
          <Input label="N° contribuable (NCC, IFU, NIF…)" value={form.company_tax_id} onChange={set('company_tax_id')} maxLength={100} />
          <Textarea label="Coordonnées bancaires / Mobile Money" value={form.bank_details} onChange={set('bank_details')} maxLength={1000} />
          <Input label="Pied de page" value={form.footer} onChange={set('footer')} maxLength={300} />
        </div>
      </Card>
      <div className="flex justify-end"><Button type="submit" loading={save.isPending}>Enregistrer</Button></div>
    </form>
  )
}

export function BillingSettingsPage() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const settings = useQuery({ queryKey: bfxKey(orgId, 'settings'), queryFn: () => api.bfxSettings(orgId) })
  if (!can('billfx.settings')) return <EmptyState title="Accès restreint" description="La configuration de la facturation est réservée aux responsables." />
  if (settings.isLoading) return <LoadingState />
  if (settings.error) return <ErrorState error={settings.error} onRetry={settings.refetch} />
  return <SettingsForm initial={settings.data} />
}
