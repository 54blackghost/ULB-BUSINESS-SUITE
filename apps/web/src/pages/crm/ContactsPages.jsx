/**
 * Contacts : référentiel clients partagé par RelanceFX et TeamBox.
 * Accessible dès que l'un des deux logiciels est actif (même règle que l'API).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Archive, ArrowLeft, Contact as ContactIcon, Inbox, Pencil, Plus, Target } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ContactFormModal, ContactKindIcon, ContactLinks } from '../../components/crm/index.jsx'
import { RelatedDocuments } from '../../components/billing/RelatedDocuments.jsx'
import { Can } from '../../components/layout/guards.jsx'
import { ModuleGate, useUsableModules } from '../../components/layout/ModuleGate.jsx'
import { Alert, Badge, Button, Card, DataTable, EmptyState, ErrorState, Input, LoadingState, PageHeader, Pagination } from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { CHANNELS, CONTACT_SOURCES, CONVERSATION_STATUS, LEAD_STATUS, userName } from '../../lib/crm.js'
import { formatDate, formatDateTime, formatMoney } from '../../lib/format.js'
import { useDebouncedValue } from '../../lib/hooks.js'

const CONTACT_MODULES = ['relancefx', 'teambox', 'billfx']

/* ------------------------------------------------------------------ Liste */
function ContactsContent() {
  const api = useApi()
  const { orgId } = useOrganization()
  const navigate = useNavigate()
  const [term, setTerm] = useState('')
  const [archived, setArchived] = useState(false)
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const q = useDebouncedValue(term.trim())

  const contacts = useQuery({
    queryKey: ['org', orgId, 'contacts', 'list', { q, archived, page }],
    queryFn: () => api.contacts(orgId, { q, archived: archived ? 'true' : undefined, page }),
    placeholderData: (prev) => prev,
  })

  const columns = [
    {
      key: 'name',
      header: 'Contact',
      render: (c) => (
        <Link to={`/contacts/${c.id}`} className="flex items-center gap-2 font-medium hover:underline">
          <ContactKindIcon kind={c.kind} className="size-4 text-ink-400" /> {c.display_name}
        </Link>
      ),
    },
    { key: 'company_name', header: 'Société', className: 'hidden md:table-cell' },
    { key: 'phone', header: 'Téléphone', render: (c) => c.phone || c.whatsapp || '—' },
    { key: 'email', header: 'E-mail', className: 'hidden lg:table-cell', render: (c) => c.email || '—' },
    { key: 'owner', header: 'Responsable', className: 'hidden lg:table-cell', render: (c) => userName(c.owner) },
    { key: 'created_at', header: 'Créé le', className: 'hidden sm:table-cell', render: (c) => formatDate(c.created_at) },
  ]

  return (
    <>
      <PageHeader
        title="Contacts"
        description="Vos clients et prospects, partagés entre RelanceFX et TeamBox."
        actions={
          <Can permission="contacts.manage">
            <Button icon={Plus} onClick={() => setCreating(true)}>Nouveau contact</Button>
          </Can>
        }
      />
      <Card>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="min-w-60 flex-1">
            <Input label="Rechercher" value={term} onChange={(e) => { setTerm(e.target.value); setPage(1) }} placeholder="Nom, société, téléphone, e-mail…" />
          </div>
          <label className="flex items-center gap-2 pb-2 text-sm">
            <input type="checkbox" checked={archived} onChange={(e) => { setArchived(e.target.checked); setPage(1) }} /> Archivés
          </label>
        </div>
        {contacts.isLoading && <LoadingState />}
        {contacts.error && <ErrorState error={contacts.error} onRetry={contacts.refetch} />}
        {contacts.data && (
          <DataTable
            columns={columns}
            rows={contacts.data.results}
            empty={<EmptyState icon={ContactIcon} title="Aucun contact" description={q ? 'Aucun résultat pour cette recherche.' : 'Ajoutez votre premier client ou prospect.'} />}
          />
        )}
        <Pagination page={page} data={contacts.data} onPage={setPage} />
      </Card>
      {creating && <ContactFormModal open onClose={() => setCreating(false)} onSaved={(c) => navigate(`/contacts/${c.id}`)} />}
    </>
  )
}

export function ContactsPage() {
  return (
    <ModuleGate modules={CONTACT_MODULES} permission="contacts.view">
      <ContactsContent />
    </ModuleGate>
  )
}

/* ------------------------------------------------------------------ Fiche */
function RelatedLeads({ contactId }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const leads = useQuery({
    queryKey: ['org', orgId, 'rfx', 'leads', { contact: contactId }],
    queryFn: () => api.rfxLeads(orgId, { contact: contactId, page_size: 20 }),
  })
  return (
    <Card>
      <h2 className="mb-3 flex items-center gap-2 font-semibold"><Target className="size-4 text-brand-600" aria-hidden /> Opportunités</h2>
      {leads.isLoading && <LoadingState />}
      {leads.data?.results?.length === 0 && <p className="text-sm text-ink-400">Aucune opportunité visible.</p>}
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {leads.data?.results?.map((l) => (
          <li key={l.id} className="flex items-center justify-between gap-2 py-2 text-sm">
            <Link to={`/apps/relancefx/leads/${l.id}`} className="font-medium hover:underline">{l.title}</Link>
            <span className="flex items-center gap-2">
              <span className="text-ink-500">{formatMoney(l.value, l.currency)}</span>
              <Badge tone={LEAD_STATUS[l.status]?.tone}>{l.stage?.name ?? LEAD_STATUS[l.status]?.label}</Badge>
            </span>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function RelatedConversations({ contactId }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const convs = useQuery({
    queryKey: ['org', orgId, 'tb', 'conversations', { contact: contactId }],
    queryFn: () => api.tbConversations(orgId, { contact: contactId, status: 'all', page_size: 20 }),
  })
  return (
    <Card>
      <h2 className="mb-3 flex items-center gap-2 font-semibold"><Inbox className="size-4 text-brand-600" aria-hidden /> Conversations</h2>
      {convs.isLoading && <LoadingState />}
      {convs.data?.results?.length === 0 && <p className="text-sm text-ink-400">Aucune conversation visible.</p>}
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {convs.data?.results?.map((c) => (
          <li key={c.id} className="flex items-center justify-between gap-2 py-2 text-sm">
            <Link to={`/apps/teambox/${c.id}`} className="min-w-0 flex-1 truncate hover:underline">
              <span className="font-medium">{CHANNELS[c.channel]}</span> · {c.subject || c.last_message_preview}
            </Link>
            <Badge tone={CONVERSATION_STATUS[c.status]?.tone}>{CONVERSATION_STATUS[c.status]?.label}</Badge>
          </li>
        ))}
      </ul>
    </Card>
  )
}

function ContactDetailContent() {
  const { contactId } = useParams()
  const api = useApi()
  const { orgId, can } = useOrganization()
  const { has } = useUsableModules()
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)

  const contact = useQuery({
    queryKey: ['org', orgId, 'contacts', 'detail', contactId],
    queryFn: () => api.contact(orgId, contactId),
  })
  const archive = useMutation({
    mutationFn: () => api.archiveContact(orgId, contactId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['org', orgId, 'contacts'] }),
  })

  if (contact.isLoading) return <LoadingState />
  if (contact.error) return <ErrorState error={contact.error} onRetry={contact.refetch} />
  const c = contact.data

  return (
    <>
      <Link to="/contacts" className="mb-4 inline-flex items-center gap-1 text-sm text-ink-500 hover:text-ink-800 dark:hover:text-ink-200">
        <ArrowLeft className="size-4" /> Contacts
      </Link>
      <PageHeader
        title={c.display_name}
        description={[c.job_title, c.kind === 'person' ? c.company_name : null].filter(Boolean).join(' · ') || null}
        actions={
          <Can permission="contacts.manage">
            <Button variant="secondary" icon={Pencil} onClick={() => setEditing(true)}>Modifier</Button>
            {!c.is_archived && (
              <Button variant="ghost" icon={Archive} loading={archive.isPending}
                onClick={() => window.confirm('Archiver ce contact ? Il restera visible dans l’historique.') && archive.mutate()}>
                Archiver
              </Button>
            )}
          </Can>
        }
      />
      {c.is_archived && <div className="mb-4"><Alert tone="info">Ce contact est archivé.</Alert></div>}
      {archive.error && <div className="mb-4"><Alert>{archive.error.userMessage}</Alert></div>}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6">
          <Card>
            <h2 className="mb-3 font-semibold">Coordonnées</h2>
            <ContactLinks contact={c} />
            <dl className="mt-4 space-y-2 text-sm">
              {[
                ['Ville', [c.city, c.country_code].filter(Boolean).join(', ')],
                ['Origine', CONTACT_SOURCES[c.source]],
                ['Responsable', userName(c.owner)],
                ['Marketing', c.marketing_consent ? `Consentement le ${formatDateTime(c.marketing_consent_at)}` : 'Pas de consentement'],
                ['Créé le', formatDate(c.created_at)],
              ].map(([k, v]) => (
                <div key={k} className="flex justify-between gap-4">
                  <dt className="text-ink-400">{k}</dt>
                  <dd className="text-right">{v || '—'}</dd>
                </div>
              ))}
            </dl>
            {c.tags?.length > 0 && (
              <div className="mt-4 flex flex-wrap gap-1">{c.tags.map((t) => <Badge key={t}>{t}</Badge>)}</div>
            )}
          </Card>
          {c.notes && (
            <Card>
              <h2 className="mb-2 font-semibold">Notes</h2>
              <p className="whitespace-pre-wrap text-sm text-ink-600 dark:text-ink-300">{c.notes}</p>
            </Card>
          )}
        </div>
        <div className="space-y-6 lg:col-span-2">
          {has('relancefx') && can('relancefx.view') && <RelatedLeads contactId={c.id} />}
          {has('teambox') && can('teambox.view') && <RelatedConversations contactId={c.id} />}
          <RelatedDocuments filter={{ contact: c.id }} newQuery={{ contact: c.id }} />
        </div>
      </div>
      {editing && (
        <ContactFormModal
          open
          contact={c}
          onClose={() => setEditing(false)}
          onSaved={(saved) => queryClient.setQueryData(['org', orgId, 'contacts', 'detail', contactId], saved)}
        />
      )}
    </>
  )
}

export function ContactDetailPage() {
  return (
    <ModuleGate modules={CONTACT_MODULES} permission="contacts.view">
      <ContactDetailContent />
    </ModuleGate>
  )
}
