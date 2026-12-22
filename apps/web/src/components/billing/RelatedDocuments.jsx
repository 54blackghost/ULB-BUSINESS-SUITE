/**
 * Devis et factures BillFX liés à un contact ou à une opportunité RelanceFX.
 *
 * Composant volontairement léger (pas d'import des pages BillFX) : il est affiché dans les
 * fiches Contacts et RelanceFX sans alourdir leur code. Il ne s'affiche que si BillFX est
 * utilisable et que le rôle a `billfx.view` ; l'API applique de toute façon la visibilité
 * (sans billfx.view_all, seuls les documents dont on est responsable sont renvoyés).
 */
import { useQuery } from '@tanstack/react-query'
import { Plus } from 'lucide-react'
import { Link } from 'react-router'

import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { documentStatus, documentTitle } from '../../lib/billing.js'
import { formatMoney } from '../../lib/format.js'
import { useUsableModules } from '../layout/ModuleGate.jsx'
import { Badge, Button, Card } from '../ui/index.jsx'

/** `filter` : { contact: id } ou { source_reference: leadId } ; `newQuery` : paramètres du bouton « Devis ». */
export function RelatedDocuments({ filter, newQuery, title = 'Devis et factures' }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const { has } = useUsableModules()
  const enabled = has('billfx') && can('billfx.view')
  const docs = useQuery({
    queryKey: ['org', orgId, 'bfx', 'documents', 'related', filter],
    queryFn: () => api.bfxDocuments(orgId, { ...filter, page_size: 10 }),
    enabled,
  })
  if (!enabled) return null
  const search = new URLSearchParams(newQuery).toString()
  return (
    <Card>
      <div className="mb-2 flex items-center justify-between">
        <h2 className="font-semibold">{title}</h2>
        {can('billfx.manage') && (
          <Link to={`/apps/billfx/new/quote?${search}`}><Button size="sm" variant="secondary" icon={Plus}>Devis</Button></Link>
        )}
      </div>
      {docs.data?.results?.length === 0 && <p className="text-sm text-ink-400">Aucun document.</p>}
      <ul className="divide-y divide-ink-100 dark:divide-ink-800">
        {docs.data?.results?.map((d) => {
          const st = documentStatus(d)
          return (
            <li key={d.id} className="flex items-center gap-3 py-2 text-sm">
              <Link to={`/apps/billfx/documents/${d.id}`} className="min-w-0 flex-1 truncate font-medium hover:underline">{documentTitle(d)}</Link>
              <span>{formatMoney(d.total, d.currency)}</span>
              <Badge tone={st.tone}>{st.label}</Badge>
            </li>
          )
        })}
      </ul>
    </Card>
  )
}
