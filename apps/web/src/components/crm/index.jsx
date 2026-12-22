/**
 * Composants partagés par Contacts, RelanceFX et TeamBox.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Building2, Mail, MessageCircle, Phone, Search, User, X } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'

import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { CONTACT_KINDS, CONTACT_SOURCES, compact, mailHref, phoneHref, toOptions, whatsappHref } from '../../lib/crm.js'
import { useDebouncedValue } from '../../lib/hooks.js'
import { Alert, Button, Input, Modal, Select, Textarea } from '../ui/index.jsx'

/* ------------------------------------------------------------------ Coordonnées cliquables (liens assainis) */
export function ContactLinks({ contact }) {
  const links = [
    { href: phoneHref(contact.phone), icon: Phone, label: contact.phone },
    { href: whatsappHref(contact.whatsapp), icon: MessageCircle, label: contact.whatsapp, external: true },
    { href: mailHref(contact.email), icon: Mail, label: contact.email },
  ].filter((l) => l.href)
  if (!links.length) return <p className="text-sm text-ink-400">Aucune coordonnée.</p>
  return (
    <ul className="space-y-1.5 text-sm">
      {links.map(({ href, icon: Icon, label, external }) => (
        <li key={href}>
          <a
            href={href}
            {...(external ? { target: '_blank', rel: 'noopener noreferrer' } : {})}
            className="inline-flex items-center gap-2 text-ink-700 hover:text-brand-700 dark:text-ink-200"
          >
            <Icon className="size-4 text-ink-400" aria-hidden /> {label}
          </a>
        </li>
      ))}
    </ul>
  )
}

export function ContactKindIcon({ kind, className = 'size-4' }) {
  const Icon = kind === 'company' ? Building2 : User
  return <Icon className={className} aria-hidden />
}

/* ------------------------------------------------------------------ Sélecteur de contact (recherche serveur) */
export function ContactPicker({ value, onChange, label = 'Contact', error }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const [term, setTerm] = useState('')
  const q = useDebouncedValue(term.trim())
  const results = useQuery({
    queryKey: ['org', orgId, 'contacts', 'picker', q],
    queryFn: () => api.contacts(orgId, { q, page_size: 8 }),
    enabled: !value && q.length >= 2,
  })

  if (value) {
    return (
      <div className="space-y-1.5">
        <p className="text-sm font-medium text-ink-700 dark:text-ink-200">{label}</p>
        <div className="flex items-center justify-between rounded-lg bg-ink-50 px-3 py-2 text-sm ring-1 ring-ink-200 dark:bg-ink-800 dark:ring-ink-700">
          <span className="flex items-center gap-2">
            <ContactKindIcon kind={value.kind} /> {value.display_name}
          </span>
          <button type="button" onClick={() => onChange(null)} className="text-ink-400 hover:text-ink-700" aria-label="Changer de contact">
            <X className="size-4" />
          </button>
        </div>
      </div>
    )
  }
  return (
    <div className="space-y-1.5">
      <Input label={label} value={term} onChange={(e) => setTerm(e.target.value)} placeholder="Nom, société, téléphone, e-mail…" error={error} />
      {q.length >= 2 && (
        <ul className="max-h-48 overflow-y-auto rounded-lg ring-1 ring-ink-100 dark:ring-ink-800" role="listbox" aria-label="Résultats">
          {results.isLoading && <li className="px-3 py-2 text-sm text-ink-400">Recherche…</li>}
          {results.data?.results?.length === 0 && <li className="px-3 py-2 text-sm text-ink-400">Aucun contact trouvé.</li>}
          {results.data?.results?.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                role="option"
                aria-selected={false}
                onClick={() => onChange(c)}
                className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm hover:bg-ink-50 dark:hover:bg-ink-800"
              >
                <ContactKindIcon kind={c.kind} />
                <span className="flex-1 truncate">{c.display_name}</span>
                <span className="truncate text-xs text-ink-400">{c.phone || c.email}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      {q.length < 2 && (
        <p className="flex items-center gap-1 text-xs text-ink-400">
          <Search className="size-3" aria-hidden /> Tapez au moins 2 caractères.
        </p>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ Formulaire contact (création / édition) */
const EMPTY_CONTACT = {
  kind: 'person',
  first_name: '',
  last_name: '',
  company_name: '',
  job_title: '',
  email: '',
  phone: '',
  whatsapp: '',
  city: '',
  country_code: '',
  source: 'manual',
  notes: '',
  marketing_consent: false,
}

function toForm(contact) {
  if (!contact) return EMPTY_CONTACT
  return Object.fromEntries(Object.keys(EMPTY_CONTACT).map((k) => [k, contact[k] ?? EMPTY_CONTACT[k]]))
}

/**
 * Création ou modification d'un contact. En création, un doublon probable (même e-mail
 * ou téléphone) est signalé par l'API (409) : l'utilisateur choisit d'ouvrir l'existant
 * ou de créer quand même.
 */
export function ContactFormModal({ open, onClose, contact, defaults, onSaved }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const queryClient = useQueryClient()
  const [form, setForm] = useState(() => ({ ...toForm(contact), ...defaults }))
  const [tagsText, setTagsText] = useState((contact?.tags ?? []).join(', '))
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.type === 'checkbox' ? e.target.checked : e.target.value }))

  const save = useMutation({
    mutationFn: ({ allowDuplicate }) => {
      const tags = tagsText.split(',').map((t) => t.trim()).filter(Boolean)
      const payload = { ...form, tags }
      if (contact) return api.updateContact(orgId, contact.id, payload)
      return api.createContact(orgId, { ...compact(payload), marketing_consent: form.marketing_consent }, { allowDuplicate })
    },
    onSuccess: (saved) => {
      queryClient.invalidateQueries({ queryKey: ['org', orgId, 'contacts'] })
      onSaved?.(saved)
      onClose()
    },
  })
  const err = save.error
  const fieldErrors = err?.fieldErrors ?? {}
  const duplicateId = err?.code === 'contact_duplicate' ? err.details?.existing_id : null

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={contact ? 'Modifier le contact' : 'Nouveau contact'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>Annuler</Button>
          <Button loading={save.isPending} onClick={() => save.mutate({ allowDuplicate: false })}>Enregistrer</Button>
        </>
      }
    >
      <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); save.mutate({ allowDuplicate: false }) }}>
        {err && !duplicateId && <div className="sm:col-span-2"><Alert>{err.userMessage}</Alert></div>}
        {duplicateId && (
          <div className="sm:col-span-2">
            <Alert tone="info">
              Un contact avec ce téléphone ou cet e-mail existe déjà.{' '}
              <Link to={`/contacts/${duplicateId}`} className="font-medium underline" onClick={onClose}>Ouvrir l'existant</Link>
              {' · '}
              <button type="button" className="font-medium underline" onClick={() => save.mutate({ allowDuplicate: true })}>
                Créer quand même
              </button>
            </Alert>
          </div>
        )}
        <Select label="Type" value={form.kind} onChange={set('kind')} options={toOptions(CONTACT_KINDS)} />
        <Select label="Origine" value={form.source} onChange={set('source')} options={toOptions(CONTACT_SOURCES)} />
        <Input label="Prénom" value={form.first_name} onChange={set('first_name')} maxLength={100} error={fieldErrors.first_name} />
        <Input label="Nom" value={form.last_name} onChange={set('last_name')} maxLength={100} error={fieldErrors.last_name} />
        <Input label="Société" value={form.company_name} onChange={set('company_name')} maxLength={200} error={fieldErrors.company_name} />
        <Input label="Fonction" value={form.job_title} onChange={set('job_title')} maxLength={100} error={fieldErrors.job_title} />
        <Input label="Téléphone" type="tel" value={form.phone} onChange={set('phone')} maxLength={30} error={fieldErrors.phone} />
        <Input label="WhatsApp" type="tel" value={form.whatsapp} onChange={set('whatsapp')} maxLength={30} error={fieldErrors.whatsapp} />
        <Input label="E-mail" type="email" value={form.email} onChange={set('email')} maxLength={254} error={fieldErrors.email} />
        <Input label="Ville" value={form.city} onChange={set('city')} maxLength={100} error={fieldErrors.city} />
        <Input label="Pays (code ISO)" value={form.country_code} onChange={set('country_code')} maxLength={2} placeholder="CI" error={fieldErrors.country_code} />
        <Input label="Étiquettes" value={tagsText} onChange={(e) => setTagsText(e.target.value)} hint="Séparées par des virgules" error={fieldErrors.tags} />
        <div className="sm:col-span-2">
          <Textarea label="Notes" value={form.notes} onChange={set('notes')} maxLength={5000} error={fieldErrors.notes} />
        </div>
        <label className="flex items-start gap-2 text-sm sm:col-span-2">
          <input type="checkbox" checked={form.marketing_consent} onChange={set('marketing_consent')} className="mt-0.5" />
          <span>Le contact accepte de recevoir des communications marketing (consentement horodaté).</span>
        </label>
        {fieldErrors.non_field_errors && <div className="sm:col-span-2"><Alert>{fieldErrors.non_field_errors}</Alert></div>}
        <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
      </form>
    </Modal>
  )
}
