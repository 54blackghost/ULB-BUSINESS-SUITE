import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Save, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { Can } from '../components/layout/guards.jsx'
import { Alert, Badge, Button, Card, ErrorState, Input, LoadingState, Modal, PageHeader, Select } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { ApiError } from '../lib/api/errors.js'
import { useStepUp } from '../lib/stepUp.js'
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

/**
 * Politique 2FA de l'organisation (Owner uniquement — revérifié par le serveur).
 * L'activer exige que l'Owner ait lui-même la 2FA ; la désactiver exige une re-vérification.
 */
function SecurityPolicy({ organization }) {
  const api = useApi()
  const { orgId, role } = useOrganization()
  const queryClient = useQueryClient()
  const stepUp = useStepUp()
  const isOwner = role?.slug === 'owner'
  const mutation = useMutation({
    mutationFn: (value) => stepUp(() => api.updateOrganization(orgId, { require_mfa: value })),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org', orgId] })
      queryClient.invalidateQueries({ queryKey: ['me', 'organizations'] })
    },
  })
  const enabled = organization.require_mfa

  return (
    <Card className="mt-6">
      <div className="flex flex-wrap items-start gap-4">
        <span className="rounded-full bg-brand-50 p-3 text-brand-600 dark:bg-brand-500/10 dark:text-brand-400">
          <ShieldCheck className="size-5" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">Double authentification obligatoire</h2>
            <Badge tone={enabled ? 'success' : 'neutral'}>{enabled ? 'Activée' : 'Désactivée'}</Badge>
          </div>
          <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
            Lorsqu'elle est activée, chaque membre doit s'être connecté avec un second facteur (application
            d'authentification) pour accéder aux données de {organization.name}. Les membres sans 2FA sont guidés pour
            l'activer.
          </p>
          {isOwner ? (
            <Button
              className="mt-4"
              variant={enabled ? 'secondary' : 'primary'}
              loading={mutation.isPending}
              onClick={() => mutation.mutate(!enabled)}
            >
              {enabled ? 'Ne plus exiger la 2FA' : 'Exiger la 2FA pour tous les membres'}
            </Button>
          ) : (
            <p className="mt-3 text-xs text-ink-400">Seul un Owner peut modifier ce réglage.</p>
          )}
          {mutation.error?.code === 'mfa_required' ? (
            <div className="mt-3">
              <Alert>
                Activez d'abord la double authentification sur votre propre compte,{' '}
                <Link to="/account/security" className="font-medium underline">dans la sécurité du compte</Link>.
              </Alert>
            </div>
          ) : (
            mutation.error && <div className="mt-3"><Alert>{mutation.error.userMessage}</Alert></div>
          )}
        </div>
      </div>
    </Card>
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
      <SecurityPolicy organization={org.data} />
      <Can permission="organization.delete">
        <DangerZone organization={org.data} />
      </Can>
    </>
  )
}
