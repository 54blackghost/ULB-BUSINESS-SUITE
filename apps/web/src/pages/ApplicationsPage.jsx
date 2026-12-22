import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ArrowRight, Lock, Power, Rocket } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'

import { Can, RequirePermission } from '../components/layout/guards.jsx'
import { Alert, Badge, Button, Card, EmptyState, ErrorState, LoadingState, PageHeader } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { MODULE_STATUS, ModuleIcon } from '../lib/modules.jsx'

function useModules() {
  const api = useApi()
  const { orgId } = useOrganization()
  return useQuery({ queryKey: ['org', orgId, 'modules'], queryFn: () => api.orgModules(orgId) })
}

function useModuleToggle(onDone) {
  const api = useApi()
  const { orgId } = useOrganization()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ code, activate }) => (activate ? api.activateModule(orgId, code) : api.deactivateModule(orgId, code)),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org', orgId] })
      onDone?.()
    },
  })
}

/** Logiciels disposant déjà d'un espace fonctionnel dans l'application. */
const MODULE_ROUTES = { relancefx: '/apps/relancefx', teambox: '/apps/teambox' }

function OpenModuleButton({ module }) {
  const route = MODULE_ROUTES[module.code]
  if (!route || !module.is_active || !module.is_entitled) return null
  return (
    <Link to={route}>
      <Button size="sm" icon={ArrowRight}>Ouvrir</Button>
    </Link>
  )
}

function ModuleAction({ module, toggle }) {
  if (module.is_active) {
    return (
      <Can permission="modules.activate">
        <Button size="sm" variant="secondary" icon={Power} loading={toggle.isPending && toggle.variables?.code === module.code}
          onClick={() => window.confirm(`Désactiver ${module.name} ?`) && toggle.mutate({ code: module.code, activate: false })}>
          Désactiver
        </Button>
      </Can>
    )
  }
  if (!module.is_entitled) {
    return (
      <Link to="/billing">
        <Button size="sm" variant="ghost" icon={Lock}>Changer d'offre</Button>
      </Link>
    )
  }
  return (
    <Can permission="modules.activate" fallback={<Badge>Non activé</Badge>}>
      <Button size="sm" icon={Rocket} disabled={!module.is_activable} loading={toggle.isPending && toggle.variables?.code === module.code}
        onClick={() => toggle.mutate({ code: module.code, activate: true })}>
        Activer
      </Button>
    </Can>
  )
}

function ApplicationsContent() {
  const modules = useModules()
  const toggle = useModuleToggle()

  return (
    <>
      <PageHeader title="Mes applications" description="Activez les logiciels inclus dans votre offre. Un seul compte pour tous." />
      {toggle.error && <div className="mb-4"><Alert>{toggle.error.userMessage}</Alert></div>}
      {modules.isLoading && <LoadingState />}
      {modules.error && <ErrorState error={modules.error} onRetry={modules.refetch} />}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {modules.data?.map((m) => {
          const status = MODULE_STATUS[m.status]
          return (
            <Card key={m.code} className={`flex flex-col ${m.is_active ? 'ring-2 ring-brand-500' : ''}`}>
              <div className="flex items-start justify-between">
                <span className="rounded-xl bg-ink-900 p-3 text-brand-500">
                  <ModuleIcon icon={m.icon} className="size-6" />
                </span>
                <div className="flex gap-1">
                  {m.is_active && <Badge tone="success">Actif</Badge>}
                  {status && <Badge tone={status.tone}>{status.label}</Badge>}
                </div>
              </div>
              <Link to={`/applications/${m.code}`} className="mt-4 text-lg font-semibold hover:underline">{m.name}</Link>
              <p className="text-xs font-medium uppercase tracking-wide text-ink-400">{m.category}</p>
              <p className="mt-2 flex-1 text-sm text-ink-500 dark:text-ink-400">{m.tagline}</p>
              <div className="mt-5 flex items-center justify-between">
                <span className="text-xs text-ink-400">v{m.version}</span>
                <div className="flex gap-2">
                  <OpenModuleButton module={m} />
                  <ModuleAction module={m} toggle={toggle} />
                </div>
              </div>
            </Card>
          )
        })}
      </div>
    </>
  )
}

export default function ApplicationsPage() {
  return (
    <RequirePermission permission="modules.view">
      <ApplicationsContent />
    </RequirePermission>
  )
}

export function ApplicationDetailPage() {
  const { module: code } = useParams()
  const modules = useModules()
  const [done, setDone] = useState(false)
  const toggle = useModuleToggle(() => setDone(true))

  if (modules.isLoading) return <LoadingState />
  if (modules.error) return <ErrorState error={modules.error} onRetry={modules.refetch} />
  const m = modules.data.find((x) => x.code === code)
  if (!m) return <EmptyState title="Logiciel introuvable" action={<Link to="/applications"><Button variant="secondary">Retour</Button></Link>} />

  return (
    <>
      <Link to="/applications" className="mb-4 inline-flex items-center gap-1 text-sm text-ink-500 hover:text-ink-800 dark:hover:text-ink-200">
        <ArrowLeft className="size-4" /> Mes applications
      </Link>
      <Card className="flex flex-col gap-6 md:flex-row md:items-center">
        <span className="self-start rounded-2xl bg-ink-900 p-5 text-brand-500">
          <ModuleIcon icon={m.icon} className="size-10" />
        </span>
        <div className="flex-1">
          <h1 className="text-2xl font-semibold">{m.name}</h1>
          <p className="text-ink-500 dark:text-ink-400">{m.description}</p>
        </div>
        <div className="flex gap-2">
          <OpenModuleButton module={m} />
          <ModuleAction module={m} toggle={toggle} />
        </div>
      </Card>
      {toggle.error && <div className="mt-4"><Alert>{toggle.error.userMessage}</Alert></div>}
      {done && <div className="mt-4"><Alert tone="success">Modification enregistrée.</Alert></div>}
      <Card className="mt-6">
        <EmptyState
          icon={Rocket}
          title={m.is_active ? `${m.name} est activé pour votre organisation` : `${m.name} n'est pas encore activé`}
          description={
            MODULE_ROUTES[m.code]
              ? 'Ouvrez le logiciel depuis le bouton ci-dessus ou la section « Mes logiciels » du menu.'
              : "L'espace fonctionnel complet de ce logiciel arrive dans une prochaine version de ULB Business Suite."
          }
        />
      </Card>
    </>
  )
}
