import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Save } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router'

import { Can } from '../components/layout/guards.jsx'
import { Alert, Button, Card, ErrorState, Input, LoadingState, Modal, PageHeader, Select } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { ApiError } from '../lib/api/errors.js'
import { COUNTRIES, CURRENCIES, TIMEZONES } from './OrganizationPages.jsx'

const FIELDS = ['name', 'legal_name', 'sector', 'email', 'phone', 'country_code', 'city', 'address', 'default_currency', 'timezone', 'logo_url']

function OrganizationForm({ organization }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const queryClient = useQueryClient()
  const [form, setForm] = useState(() => Object.fromEntries(FIELDS.map((f) => [f, organization[f] ?? ''])))
  const readOnly = !can('organization.update')

  const mutation = useMutation({
    mutationFn: () => {
      // N'envoie que les champs modifiés.
      const changed = Object.fromEntries(FIELDS.filter((f) => form[f] !== (organization[f] ?? '')).map((f) => [f, form[f]]))
      return api.updateOrganization(orgId, changed)
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org', orgId] })
      queryClient.invalidateQueries({ queryKey: ['me', 'organizations'] })
    },
  })
  const fe = mutation.error instanceof ApiError ? mutation.error.fieldErrors : {}
  const bind = (key) => ({ value: form[key], disabled: readOnly, error: fe[key], onChange: (e) => setForm((f) => ({ ...f, [key]: e.target.value })) })

  return (
    <form className="grid gap-4 sm:grid-cols-2" onSubmit={(e) => { e.preventDefault(); mutation.mutate() }}>
      <Input label="Nom commercial" required minLength={2} maxLength={150} {...bind('name')} />
      <Input label="Raison sociale" maxLength={200} {...bind('legal_name')} />
      <Input label="Secteur d'activité" maxLength={100} {...bind('sector')} />
      <Input label="Email professionnel" type="email" {...bind('email')} />
      <Input label="Téléphone" type="tel" maxLength={30} {...bind('phone')} />
      <Select label="Pays" options={COUNTRIES} {...bind('country_code')} />
      <Input label="Ville" maxLength={100} {...bind('city')} />
      <Input label="Adresse" maxLength={500} {...bind('address')} />
      <Select label="Devise principale" options={CURRENCIES} {...bind('default_currency')} />
      <Select label="Fuseau horaire" options={TIMEZONES} {...bind('timezone')} />
      <div className="sm:col-span-2">
        <Input label="URL du logo" type="url" placeholder="https://…" hint="Image servie en https uniquement." {...bind('logo_url')} />
      </div>
      {mutation.error && !Object.keys(fe).length && <div className="sm:col-span-2"><Alert>{mutation.error.userMessage}</Alert></div>}
      {mutation.isSuccess && <div className="sm:col-span-2"><Alert tone="success">Modifications enregistrées.</Alert></div>}
      {!readOnly && (
        <div className="flex justify-end sm:col-span-2">
          <Button type="submit" icon={Save} loading={mutation.isPending}>Enregistrer</Button>
        </div>
      )}
    </form>
  )
}

function DangerZone({ organization }) {
  const api = useApi()
  const { orgId, refetch } = useOrganization()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [confirm, setConfirm] = useState('')
  const mutation = useMutation({
    mutationFn: () => api.deactivateOrganization(orgId, confirm),
    onSuccess: async () => {
      setOpen(false)
      await refetch()
      navigate('/dashboard')
    },
  })

  return (
    <Card className="mt-6 ring-red-200 dark:ring-red-500/30">
      <h2 className="font-semibold text-red-600">Zone sensible</h2>
      <p className="mt-1 text-sm text-ink-500">
        La désactivation coupe l'accès de tous les membres. Les données sont conservées selon nos obligations légales.
      </p>
      <Button variant="danger" className="mt-4" onClick={() => setOpen(true)}>Désactiver l'organisation</Button>
      <Modal
        open={open}
        onClose={() => setOpen(false)}
        title="Désactiver l'organisation"
        footer={
          <>
            <Button variant="ghost" onClick={() => setOpen(false)}>Annuler</Button>
            <Button variant="danger" disabled={confirm !== organization.slug} loading={mutation.isPending} onClick={() => mutation.mutate()}>
              Désactiver définitivement
            </Button>
          </>
        }
      >
        <p className="mb-4 text-sm">
          Pour confirmer, saisissez l'identifiant <code className="rounded bg-ink-100 px-1 dark:bg-ink-800">{organization.slug}</code>
        </p>
        <Input label="Identifiant" value={confirm} onChange={(e) => setConfirm(e.target.value)} autoComplete="off" />
        {mutation.error && <div className="mt-3"><Alert>{mutation.error.userMessage}</Alert></div>}
      </Modal>
    </Card>
  )
}

export default function SettingsPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const org = useQuery({ queryKey: ['org', orgId, 'details'], queryFn: () => api.organization(orgId) })

  if (org.isLoading) return <LoadingState />
  if (org.error) return <ErrorState error={org.error} onRetry={org.refetch} />

  return (
    <>
      <PageHeader title="Paramètres" description="Informations de votre entreprise." />
      <Card>
        <OrganizationForm key={org.data.updated_at} organization={org.data} />
      </Card>
      <Can permission="organization.delete">
        <DangerZone organization={org.data} />
      </Can>
    </>
  )
}
