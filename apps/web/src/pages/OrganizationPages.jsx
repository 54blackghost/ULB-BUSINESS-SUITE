import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Building2, Plus, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { Alert, Avatar, Badge, Button, Card, Input, PageHeader, Select } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { ApiError } from '../lib/api/errors.js'
import { useMe } from '../lib/hooks.js'

export const COUNTRIES = [
  ['CI', "Côte d'Ivoire"], ['SN', 'Sénégal'], ['CM', 'Cameroun'], ['BJ', 'Bénin'], ['BF', 'Burkina Faso'],
  ['ML', 'Mali'], ['TG', 'Togo'], ['NE', 'Niger'], ['GA', 'Gabon'], ['CG', 'Congo'], ['CD', 'RD Congo'],
  ['GN', 'Guinée'], ['MA', 'Maroc'], ['TN', 'Tunisie'], ['NG', 'Nigeria'], ['GH', 'Ghana'], ['KE', 'Kenya'],
  ['FR', 'France'],
].map(([value, label]) => ({ value, label }))

export const CURRENCIES = ['XOF', 'XAF', 'CDF', 'GNF', 'MAD', 'TND', 'NGN', 'GHS', 'KES', 'EUR', 'USD'].map((c) => ({
  value: c,
  label: c,
}))

export const TIMEZONES = [
  'Africa/Abidjan', 'Africa/Dakar', 'Africa/Douala', 'Africa/Lagos', 'Africa/Kinshasa', 'Africa/Casablanca',
  'Africa/Tunis', 'Africa/Accra', 'Africa/Nairobi', 'Europe/Paris',
].map((t) => ({ value: t, label: t }))

export function NewOrganizationPage() {
  const api = useApi()
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { switchOrganization, memberships } = useOrganization()
  const [form, setForm] = useState({
    name: '', legal_name: '', country_code: 'CI', city: '', default_currency: 'XOF',
    timezone: 'Africa/Abidjan', sector: '', email: '', phone: '',
  })

  const mutation = useMutation({
    mutationFn: (data) => api.createOrganization(data),
    onSuccess: async (org) => {
      await queryClient.invalidateQueries({ queryKey: ['me', 'organizations'] })
      switchOrganization(org.id)
      navigate('/dashboard')
    },
  })
  const fieldErrors = mutation.error instanceof ApiError ? mutation.error.fieldErrors : {}
  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }))
  const me = useMe()

  return (
    <div className="mx-auto max-w-2xl">
      {me.data?.platform_role && !memberships.length && (
        <div className="mb-6">
          <Alert tone="info">
            Vous faites partie de l'équipe ULB.{' '}
            <Link to="/platform" className="inline-flex items-center gap-1 font-medium underline">
              <ShieldCheck className="size-4" aria-hidden /> Ouvrir la console d'administration
            </Link>
          </Alert>
        </div>
      )}
      <PageHeader
        title={memberships.length ? 'Nouvelle organisation' : 'Créez votre entreprise'}
        description="Votre espace de travail sécurisé, isolé des autres entreprises. Vous en serez le propriétaire (Owner)."
      />
      <Card>
        <form
          className="grid gap-4 sm:grid-cols-2"
          onSubmit={(e) => {
            e.preventDefault()
            mutation.mutate(Object.fromEntries(Object.entries(form).filter(([, v]) => v !== '')))
          }}
        >
          <div className="sm:col-span-2">
            <Input label="Nom commercial *" required minLength={2} maxLength={150} value={form.name} onChange={set('name')} error={fieldErrors.name} />
          </div>
          <Input label="Raison sociale" maxLength={200} value={form.legal_name} onChange={set('legal_name')} error={fieldErrors.legal_name} />
          <Input label="Secteur d'activité" maxLength={100} value={form.sector} onChange={set('sector')} error={fieldErrors.sector} />
          <Select label="Pays *" options={COUNTRIES} value={form.country_code} onChange={set('country_code')} error={fieldErrors.country_code} />
          <Input label="Ville" maxLength={100} value={form.city} onChange={set('city')} error={fieldErrors.city} />
          <Select label="Devise principale" options={CURRENCIES} value={form.default_currency} onChange={set('default_currency')} error={fieldErrors.default_currency} />
          <Select label="Fuseau horaire" options={TIMEZONES} value={form.timezone} onChange={set('timezone')} error={fieldErrors.timezone} />
          <Input label="Email professionnel" type="email" maxLength={254} value={form.email} onChange={set('email')} error={fieldErrors.email} />
          <Input label="Téléphone" type="tel" maxLength={30} value={form.phone} onChange={set('phone')} error={fieldErrors.phone} />
          {mutation.error && !Object.keys(fieldErrors).length && (
            <div className="sm:col-span-2">
              <Alert>{mutation.error.userMessage}</Alert>
            </div>
          )}
          <div className="flex justify-end gap-2 sm:col-span-2">
            {memberships.length > 0 && (
              <Button variant="ghost" onClick={() => navigate(-1)}>Annuler</Button>
            )}
            <Button type="submit" loading={mutation.isPending} icon={Building2}>Créer l'organisation</Button>
          </div>
        </form>
      </Card>
    </div>
  )
}

export function OrganizationsPage() {
  const { memberships, organization, switchOrganization } = useOrganization()
  const navigate = useNavigate()
  return (
    <>
      <PageHeader
        title="Mes organisations"
        description="Passez d'un espace de travail à l'autre sans vous déconnecter."
        actions={<Link to="/organizations/new"><Button icon={Plus}>Nouvelle organisation</Button></Link>}
      />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {memberships.map((m) => (
          <Card key={m.organization.id} className="flex flex-col gap-4">
            <div className="flex items-center gap-3">
              <Avatar name={m.organization.name} src={m.organization.logo_url} />
              <div className="min-w-0">
                <p className="truncate font-medium">{m.organization.name}</p>
                <p className="text-xs text-ink-400">{m.organization.city || m.organization.country_code}</p>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <Badge tone="brand">{m.role.name}</Badge>
              {m.organization.id === organization?.id ? (
                <Badge tone="success">Active</Badge>
              ) : (
                <Button size="sm" variant="secondary" onClick={() => { switchOrganization(m.organization.id); navigate('/dashboard') }}>
                  Ouvrir
                </Button>
              )}
            </div>
          </Card>
        ))}
      </div>
    </>
  )
}
