/**
 * TeamBox — boîte de réception partagée.
 *
 * Trois colonnes : conversations | fil de messages | contact & opportunités RelanceFX.
 * V1 : les messages sortants sont JOURNALISÉS (aucun envoi réel WhatsApp/e-mail) ;
 * les connecteurs de canaux arriveront avec les intégrations.
 *
 * Visibilité : sans teambox.view_all, l'API ne renvoie que les conversations
 * assignées à l'utilisateur ou non assignées.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Inbox, Info, MessageSquarePlus, Plus, Send, StickyNote, Target, UserPlus } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ContactFormModal, ContactLinks, ContactPicker } from '../../components/crm/index.jsx'
import { Can } from '../../components/layout/guards.jsx'
import { ModuleGate, useUsableModules } from '../../components/layout/ModuleGate.jsx'
import { Alert, Avatar, Badge, Button, Card, EmptyState, ErrorState, Input, LoadingState, Modal, Select, Textarea } from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { CHANNELS, CONVERSATION_STATUS, LEAD_STATUS, toOptions, userName } from '../../lib/crm.js'
import { formatDateTime, formatMoney } from '../../lib/format.js'
import { useDebouncedValue, useMe } from '../../lib/hooks.js'
import { LeadFormModal } from './RelanceFXPages.jsx'

const tbKey = (orgId, ...rest) => ['org', orgId, 'tb', ...rest]
const POLL_MS = 10_000

function useInvalidateTb() {
  const queryClient = useQueryClient()
  const { orgId } = useOrganization()
  return () => queryClient.invalidateQueries({ queryKey: tbKey(orgId) })
}

/* ------------------------------------------------------------------ Nouvelle conversation */
function NewConversationModal({ onClose, onCreated }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateTb()
  const [contact, setContact] = useState(null)
  const [creatingContact, setCreatingContact] = useState(false)
  const [form, setForm] = useState({ channel: 'whatsapp', subject: '', body: '', direction: 'inbound' })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const save = useMutation({
    mutationFn: () => api.tbCreateConversation(orgId, { ...form, contact_id: contact?.id, assign_to_me: true }),
    onSuccess: (conv) => { invalidate(); onCreated(conv) },
  })
  const errors = save.error?.fieldErrors ?? {}

  return (
    <>
      <Modal open={!creatingContact} onClose={onClose} title="Nouvelle conversation"
        footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} disabled={!contact || !form.body.trim()} onClick={() => save.mutate()}>Créer</Button></>}>
        <div className="grid gap-4 sm:grid-cols-2">
          {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
          <div className="sm:col-span-2">
            <ContactPicker value={contact} onChange={setContact} error={errors.contact_id} />
            {!contact && can('contacts.manage') && (
              <button type="button" onClick={() => setCreatingContact(true)} className="mt-2 inline-flex items-center gap-1 text-sm text-brand-700 hover:underline">
                <UserPlus className="size-4" aria-hidden /> Nouveau contact
              </button>
            )}
          </div>
          <Select label="Canal" value={form.channel} onChange={set('channel')} options={toOptions(CHANNELS)} />
          <Select label="Premier message" value={form.direction} onChange={set('direction')}
            options={[{ value: 'inbound', label: 'Reçu du client' }, { value: 'outbound', label: 'Envoyé au client' }]} />
          <div className="sm:col-span-2"><Input label="Objet (facultatif)" value={form.subject} onChange={set('subject')} maxLength={200} /></div>
          <div className="sm:col-span-2"><Textarea label="Message" value={form.body} onChange={set('body')} maxLength={5000} rows={4} error={errors.body} /></div>
        </div>
      </Modal>
      {creatingContact && (
        <ContactFormModal open defaults={{ source: 'teambox' }} onClose={() => setCreatingContact(false)} onSaved={(c) => setContact(c)} />
      )}
    </>
  )
}

/* ------------------------------------------------------------------ Liste */
function ConversationList({ selectedId }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const [status, setStatus] = useState('')
  const [assignee, setAssignee] = useState('')
  const [term, setTerm] = useState('')
  const q = useDebouncedValue(term.trim())
  const filters = { status: status || undefined, assignee: assignee || undefined, q, page_size: 50 }
  const convs = useQuery({
    queryKey: tbKey(orgId, 'conversations', filters),
    queryFn: () => api.tbConversations(orgId, filters),
    refetchInterval: POLL_MS,
    placeholderData: (prev) => prev,
  })
  const stats = useQuery({ queryKey: tbKey(orgId, 'stats'), queryFn: () => api.tbStats(orgId), refetchInterval: POLL_MS })

  return (
    <div className="flex min-h-0 flex-col">
      {stats.data && (
        <div className="mb-3 grid grid-cols-4 gap-1 text-center text-xs">
          {[['Ouvertes', stats.data.open], ['En attente', stats.data.pending], ['Non assignées', stats.data.unassigned], ['À moi', stats.data.mine]].map(([label, n]) => (
            <div key={label} className="rounded-lg bg-ink-100 px-1 py-1.5 dark:bg-ink-800">
              <p className="text-base font-semibold">{n}</p>
              <p className="truncate text-ink-500">{label}</p>
            </div>
          ))}
        </div>
      )}
      <div className="mb-3 space-y-2">
        <Input label="Rechercher" value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Contact, objet, message…" />
        <div className="grid grid-cols-2 gap-2">
          <Select label="Statut" value={status} onChange={(e) => setStatus(e.target.value)}
            options={[{ value: '', label: 'Non fermées' }, ...Object.entries(CONVERSATION_STATUS).map(([value, s]) => ({ value, label: s.label })), { value: 'all', label: 'Toutes' }]} />
          <Select label="Assignation" value={assignee} onChange={(e) => setAssignee(e.target.value)}
            options={[{ value: '', label: 'Toutes' }, { value: 'me', label: 'À moi' }, { value: 'unassigned', label: 'Non assignées' }]} />
        </div>
      </div>
      {convs.isLoading && <LoadingState />}
      {convs.error && <ErrorState error={convs.error} onRetry={convs.refetch} />}
      {convs.data?.results?.length === 0 && <EmptyState icon={Inbox} title="Boîte vide" description="Aucune conversation pour ces filtres." />}
      <ul className="-mx-2 flex-1 space-y-1 overflow-y-auto">
        {convs.data?.results?.map((c) => (
          <li key={c.id}>
            <Link
              to={`/apps/teambox/${c.id}`}
              aria-current={c.id === selectedId ? 'page' : undefined}
              className={`block rounded-lg px-3 py-2.5 ${c.id === selectedId ? 'bg-brand-100 dark:bg-brand-500/15' : 'hover:bg-ink-100 dark:hover:bg-ink-800'}`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="truncate text-sm font-medium">{c.contact.display_name}</span>
                <span className="shrink-0 text-[11px] text-ink-400">{formatDateTime(c.last_message_at)}</span>
              </div>
              <p className="truncate text-xs text-ink-500">{c.last_message_preview || c.subject}</p>
              <div className="mt-1 flex items-center gap-1">
                <Badge>{CHANNELS[c.channel]}</Badge>
                {c.status !== 'open' && <Badge tone={CONVERSATION_STATUS[c.status].tone}>{CONVERSATION_STATUS[c.status].label}</Badge>}
                {!c.assigned_to && <Badge tone="warning">Non assignée</Badge>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}

/* ------------------------------------------------------------------ Fil de messages */
const BUBBLE = {
  inbound: 'mr-auto bg-white ring-1 ring-ink-100 dark:bg-ink-800 dark:ring-ink-700',
  outbound: 'ml-auto bg-brand-500 text-ink-900',
  note: 'mx-auto bg-amber-50 text-amber-900 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200 dark:ring-amber-500/30',
}

function MessageThread({ conversation }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateTb()
  const [body, setBody] = useState('')
  const [direction, setDirection] = useState('outbound')
  const bottomRef = useRef(null)
  const messages = useQuery({
    queryKey: tbKey(orgId, 'messages', conversation.id),
    queryFn: () => api.tbMessages(orgId, conversation.id),
    refetchInterval: POLL_MS,
  })
  const send = useMutation({
    mutationFn: () => api.tbPostMessage(orgId, conversation.id, { direction, body: body.trim() }),
    onSuccess: () => { setBody(''); invalidate() },
  })
  const count = messages.data?.length ?? 0
  useEffect(() => {
    bottomRef.current?.scrollIntoView?.({ block: 'end' })
  }, [count])

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto rounded-xl bg-ink-50 p-4 dark:bg-ink-950">
        {messages.isLoading && <LoadingState />}
        {messages.error && <ErrorState error={messages.error} onRetry={messages.refetch} />}
        {messages.data?.map((m) =>
          m.is_system ? (
            <p key={m.id} className="text-center text-xs text-ink-400">{m.body} · {formatDateTime(m.created_at)}</p>
          ) : (
            <div key={m.id} className={`max-w-[80%] rounded-2xl px-4 py-2 text-sm ${BUBBLE[m.direction]}`}>
              {m.direction === 'note' && <p className="mb-0.5 flex items-center gap-1 text-[11px] font-semibold uppercase"><StickyNote className="size-3" aria-hidden /> Note interne</p>}
              <p className="whitespace-pre-wrap break-words">{m.body}</p>
              <p className="mt-1 text-[11px] opacity-70">
                {m.direction === 'inbound' ? conversation.contact.display_name : userName(m.author)} · {formatDateTime(m.created_at)}
                {m.direction === 'outbound' && m.delivery_status === 'logged' && ' · journalisé'}
              </p>
            </div>
          ),
        )}
        <div ref={bottomRef} />
      </div>
      {can('teambox.reply') && (
        <form className="mt-3 space-y-2" onSubmit={(e) => { e.preventDefault(); if (body.trim()) send.mutate() }}>
          <div className="flex gap-1" role="radiogroup" aria-label="Type de message">
            {[['outbound', 'Réponse'], ['note', 'Note interne'], ['inbound', 'Message reçu']].map(([value, label]) => (
              <Button key={value} size="sm" variant={direction === value ? 'primary' : 'ghost'} role="radio" aria-checked={direction === value} onClick={() => setDirection(value)}>
                {label}
              </Button>
            ))}
          </div>
          <Textarea
            label={direction === 'note' ? 'Note visible uniquement par l’équipe' : direction === 'inbound' ? 'Consigner un message reçu du client' : 'Votre réponse'}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            maxLength={5000}
            rows={3}
            onKeyDown={(e) => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && body.trim()) send.mutate() }}
          />
          {send.error && <Alert>{send.error.userMessage}</Alert>}
          <div className="flex items-center justify-between gap-2">
            <p className="flex items-center gap-1 text-xs text-ink-400">
              <Info className="size-3" aria-hidden /> V1 : les réponses sont journalisées, envoyez-les depuis votre canal habituel. Ctrl+Entrée pour valider.
            </p>
            <Button type="submit" icon={Send} loading={send.isPending} disabled={!body.trim()}>Enregistrer</Button>
          </div>
        </form>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ Panneau contact / gestion */
function LinkedLeads({ conversation }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const [creating, setCreating] = useState(false)
  const leads = useQuery({
    queryKey: ['org', orgId, 'rfx', 'leads', { contact: conversation.contact.id, all: true }],
    queryFn: () => api.rfxLeads(orgId, { contact: conversation.contact.id, page_size: 10 }),
  })
  return (
    <Card className="p-4">
      <div className="mb-2 flex items-center justify-between">
        <h3 className="flex items-center gap-1.5 text-sm font-semibold"><Target className="size-4 text-brand-600" aria-hidden /> RelanceFX</h3>
        {can('relancefx.manage') && (
          <Button size="sm" variant="secondary" icon={Plus} onClick={() => setCreating(true)}>Opportunité</Button>
        )}
      </div>
      {leads.data?.results?.length === 0 && <p className="text-xs text-ink-400">Aucune opportunité pour ce contact.</p>}
      <ul className="space-y-1.5">
        {leads.data?.results?.map((l) => (
          <li key={l.id} className="flex items-center justify-between gap-2 text-sm">
            <Link to={`/apps/relancefx/leads/${l.id}`} className="truncate hover:underline">{l.title}</Link>
            <Badge tone={LEAD_STATUS[l.status]?.tone}>{formatMoney(l.value, l.currency)}</Badge>
          </li>
        ))}
      </ul>
      {creating && (
        <LeadFormModal
          open
          onClose={() => setCreating(false)}
          defaults={{ contact: conversation.contact, source: 'teambox', source_reference: conversation.id, title: conversation.subject || '' }}
        />
      )}
    </Card>
  )
}

function ConversationPanel({ conversation }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const { has } = useUsableModules()
  const me = useMe()
  const invalidate = useInvalidateTb()
  const agents = useQuery({ queryKey: tbKey(orgId, 'agents'), queryFn: () => api.tbAgents(orgId), enabled: can('teambox.assign') })
  const assign = useMutation({ mutationFn: (userId) => api.tbAssign(orgId, conversation.id, userId), onSuccess: invalidate })
  const update = useMutation({ mutationFn: (data) => api.tbUpdateConversation(orgId, conversation.id, data), onSuccess: invalidate })
  const myId = me.data?.id
  const mine = conversation.assigned_to?.id === myId
  const error = assign.error || update.error

  return (
    <div className="space-y-4">
      <Card className="p-4">
        <Link to={`/contacts/${conversation.contact.id}`} className="font-semibold hover:underline">{conversation.contact.display_name}</Link>
        {conversation.contact.company_name && <p className="mb-2 text-xs text-ink-500">{conversation.contact.company_name}</p>}
        <ContactLinks contact={conversation.contact} />
      </Card>
      <Card className="space-y-3 p-4">
        {error && <Alert>{error.userMessage}</Alert>}
        <div>
          <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-400">Assignée à</p>
          {can('teambox.assign') ? (
            <Select label="Responsable" value={conversation.assigned_to?.id ?? ''} disabled={assign.isPending}
              onChange={(e) => assign.mutate(e.target.value || null)}
              options={[{ value: '', label: 'Personne' }, ...(agents.data ?? []).map((a) => ({ value: a.id, label: userName(a) }))]} />
          ) : (
            <div className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-sm"><Avatar name={userName(conversation.assigned_to)} size="sm" /> {userName(conversation.assigned_to)}</span>
              <Can permission="teambox.reply">
                {!conversation.assigned_to && myId && <Button size="sm" loading={assign.isPending} onClick={() => assign.mutate(myId)}>Prendre</Button>}
                {mine && <Button size="sm" variant="ghost" loading={assign.isPending} onClick={() => assign.mutate(null)}>Libérer</Button>}
              </Can>
            </div>
          )}
        </div>
        <Can permission="teambox.reply">
          <div>
            <p className="mb-1 text-xs font-medium uppercase tracking-wide text-ink-400">Statut</p>
            <div className="flex flex-wrap gap-1">
              {Object.entries(CONVERSATION_STATUS).map(([value, s]) => (
                <Button key={value} size="sm" variant={conversation.status === value ? 'primary' : 'secondary'}
                  disabled={conversation.status === value || update.isPending} onClick={() => update.mutate({ status: value })}>
                  {s.label}
                </Button>
              ))}
            </div>
          </div>
        </Can>
      </Card>
      {has('relancefx') && can('relancefx.view') && <LinkedLeads conversation={conversation} />}
    </div>
  )
}

/* ------------------------------------------------------------------ Page */
function ConversationView({ conversationId }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const conv = useQuery({
    queryKey: tbKey(orgId, 'conversation', conversationId),
    queryFn: () => api.tbConversation(orgId, conversationId),
    refetchInterval: POLL_MS,
  })
  if (conv.isLoading) return <LoadingState />
  if (conv.error) return <ErrorState error={conv.error} onRetry={conv.refetch} />
  const c = conv.data
  return (
    <div className="grid min-h-0 flex-1 gap-4 xl:grid-cols-[1fr_300px]">
      <div className="flex min-h-[60vh] flex-col">
        <div className="mb-3 flex items-center gap-2">
          <Link to="/apps/teambox" className="rounded p-1 text-ink-500 hover:bg-ink-100 lg:hidden" aria-label="Retour aux conversations">
            <ArrowLeft className="size-4" />
          </Link>
          <h2 className="truncate font-semibold">{c.subject || c.contact.display_name}</h2>
          <Badge>{CHANNELS[c.channel]}</Badge>
          <Badge tone={CONVERSATION_STATUS[c.status].tone}>{CONVERSATION_STATUS[c.status].label}</Badge>
        </div>
        <MessageThread conversation={c} />
      </div>
      <ConversationPanel conversation={c} />
    </div>
  )
}

function TeamBoxContent() {
  const { conversationId } = useParams()
  const navigate = useNavigate()
  const [creating, setCreating] = useState(false)
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">TeamBox</h1>
          <p className="text-sm text-ink-500">La boîte de réception partagée de votre équipe.</p>
        </div>
        <Can permission="teambox.reply">
          <Button icon={MessageSquarePlus} onClick={() => setCreating(true)}>Nouvelle conversation</Button>
        </Can>
      </div>
      <div className="grid gap-6 lg:grid-cols-[320px_1fr]">
        <div className={conversationId ? 'hidden lg:block' : ''}>
          <ConversationList selectedId={conversationId} />
        </div>
        {conversationId ? (
          <ConversationView key={conversationId} conversationId={conversationId} />
        ) : (
          <Card className="hidden lg:block">
            <EmptyState icon={Inbox} title="Sélectionnez une conversation" description="Les nouveaux messages apparaissent automatiquement." />
          </Card>
        )}
      </div>
      {creating && <NewConversationModal onClose={() => setCreating(false)} onCreated={(c) => { setCreating(false); navigate(`/apps/teambox/${c.id}`) }} />}
    </>
  )
}

export default function TeamBoxPage() {
  return (
    <ModuleGate modules="teambox" permission="teambox.view">
      <TeamBoxContent />
    </ModuleGate>
  )
}
