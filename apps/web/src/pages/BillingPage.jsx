import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Check, Receipt } from 'lucide-react'

import { Can, RequirePermission } from '../components/layout/guards.jsx'
import { Alert, Badge, Button, Card, DataTable, EmptyState, ErrorState, LoadingState, PageHeader } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { formatDate, formatMoney, SUBSCRIPTION_STATUS } from '../lib/format.js'

function Invoices() {
  const api = useApi()
  const { orgId } = useOrganization()
  const invoices = useQuery({ queryKey: ['org', orgId, 'invoices'], queryFn: () => api.invoices(orgId) })
  if (invoices.isLoading) return <LoadingState />
  if (invoices.error) return <ErrorState error={invoices.error} onRetry={invoices.refetch} />
  return (
    <DataTable
      rows={invoices.data.results}
      empty={<EmptyState icon={Receipt} title="Aucune facture" description="Vos factures d'abonnement ULB apparaîtront ici." />}
      columns={[
        { key: 'invoice_number', header: 'N°' },
        { key: 'issued_at', header: 'Date', render: (i) => formatDate(i.issued_at) },
        { key: 'total', header: 'Montant', render: (i) => formatMoney(i.total, i.currency) },
        { key: 'status', header: 'Statut', render: (i) => <Badge tone={i.status === 'paid' ? 'success' : 'warning'}>{i.status}</Badge> },
      ]}
    />
  )
}

function BillingContent() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const queryClient = useQueryClient()
  const subscription = useQuery({ queryKey: ['org', orgId, 'subscription'], queryFn: () => api.subscription(orgId) })
  const plans = useQuery({ queryKey: ['plans'], queryFn: api.plans, staleTime: 5 * 60_000 })

  const checkout = useMutation({
    mutationFn: (planCode) => api.checkout(orgId, planCode),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['org', orgId] }),
  })

  if (subscription.isLoading || plans.isLoading) return <LoadingState />
  if (subscription.error) return <ErrorState error={subscription.error} onRetry={subscription.refetch} />
  if (plans.error) return <ErrorState error={plans.error} onRetry={plans.refetch} />

  const current = subscription.data
  const status = current ? SUBSCRIPTION_STATUS[current.status] : null

  return (
    <>
      <PageHeader title="Abonnement" description="Choisissez l'offre adaptée à votre entreprise. Changez à tout moment." />

      {current && (
        <Card className="mb-6 flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="text-sm text-ink-500">Offre actuelle</p>
            <p className="text-xl font-semibold">{current.plan.name}</p>
          </div>
          <div className="flex items-center gap-3 text-sm">
            <Badge tone={status?.tone}>{status?.label}</Badge>
            {current.trial_ends_at && <span className="text-ink-500">Essai jusqu'au {formatDate(current.trial_ends_at)}</span>}
          </div>
        </Card>
      )}

      {checkout.error && <div className="mb-4"><Alert>{checkout.error.userMessage}</Alert></div>}
      {checkout.isSuccess && <div className="mb-4"><Alert tone="success">Votre offre a été mise à jour.</Alert></div>}

      <div className="grid gap-4 md:grid-cols-3">
        {plans.data.map((plan) => {
          const isCurrent = current?.plan.code === plan.code
          return (
            <Card key={plan.code} className={`flex flex-col ${isCurrent ? 'ring-2 ring-brand-500' : ''}`}>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold">{plan.name}</h2>
                {isCurrent && <Badge tone="brand">Actuelle</Badge>}
              </div>
              <p className="mt-1 text-sm text-ink-500">{plan.description}</p>
              <p className="mt-4">
                <span className="text-3xl font-semibold tracking-tight">{Number(plan.price) === 0 ? 'Gratuit' : formatMoney(plan.price, plan.currency)}</span>
                {Number(plan.price) > 0 && <span className="text-sm text-ink-400"> / {plan.billing_interval === 'year' ? 'an' : 'mois'}</span>}
              </p>
              <ul className="mt-4 flex-1 space-y-2 text-sm">
                {plan.features.map((f) => (
                  <li key={f} className="flex items-center gap-2">
                    <Check className="size-4 text-brand-500" aria-hidden /> {f}
                  </li>
                ))}
              </ul>
              <Can permission="subscriptions.manage">
                <Button
                  className="mt-6 w-full"
                  variant={isCurrent ? 'secondary' : 'primary'}
                  disabled={isCurrent}
                  loading={checkout.isPending && checkout.variables === plan.code}
                  onClick={() => window.confirm(`Passer à l'offre ${plan.name} ?`) && checkout.mutate(plan.code)}
                >
                  {isCurrent ? 'Offre actuelle' : plan.trial_days ? `Essayer ${plan.trial_days} jours` : 'Choisir'}
                </Button>
              </Can>
            </Card>
          )
        })}
      </div>

      {can('billing.view') && (
        <Card className="mt-6">
          <h2 className="mb-3 font-semibold">Factures ULB</h2>
          <Invoices />
        </Card>
      )}
    </>
  )
}

export default function BillingPage() {
  return (
    <RequirePermission permission="subscriptions.view">
      <BillingContent />
    </RequirePermission>
  )
}
