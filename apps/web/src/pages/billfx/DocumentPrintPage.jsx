/**
 * Version imprimable d'un devis, d'une facture ou d'un avoir (« Imprimer / PDF » du navigateur).
 *
 * Choix assumé (ADR-008) : pas de génération PDF côté serveur pour l'instant. Le navigateur produit
 * un PDF fidèle sans dépendance supplémentaire. Le document affiché est celui renvoyé par l'API :
 * coordonnées FIGÉES à l'émission, montants calculés par le serveur.
 *
 * Page hors du shell applicatif (pas de navigation), toujours en thème clair.
 */
import { useQuery } from '@tanstack/react-query'
import { Printer } from 'lucide-react'
import { useEffect } from 'react'
import { Link, useParams } from 'react-router'

import { ModuleGate } from '../../components/layout/ModuleGate.jsx'
import { Button, ErrorState, LoadingState } from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { DOCUMENT_KINDS, documentTitle } from '../../lib/billing.js'
import { formatDate, formatMoney } from '../../lib/format.js'

const lines = (...values) => values.filter(Boolean).join('\n')

function PrintableDocument() {
  const { documentId } = useParams()
  const api = useApi()
  const { orgId } = useOrganization()
  const doc = useQuery({ queryKey: ['org', orgId, 'bfx', 'document', documentId], queryFn: () => api.bfxDocument(orgId, documentId) })

  useEffect(() => {
    if (doc.data) document.title = documentTitle(doc.data)
  }, [doc.data])

  if (doc.isLoading) return <LoadingState />
  if (doc.error) return <ErrorState error={doc.error} onRetry={doc.refetch} />
  const d = doc.data
  const seller = d.seller ?? {}
  const customer = d.customer ?? {}
  const money = (v) => formatMoney(v, d.currency)

  return (
    <div className="min-h-screen bg-ink-100 py-8 text-ink-900 print:bg-white print:py-0">
      <div className="mx-auto mb-4 flex max-w-[210mm] items-center justify-between px-4 print:hidden">
        <Link to={`/apps/billfx/documents/${d.id}`} className="text-sm text-ink-600 hover:underline">← Retour au document</Link>
        <Button icon={Printer} onClick={() => window.print()}>Imprimer / Enregistrer en PDF</Button>
      </div>
      {d.status === 'draft' && (
        <p className="mx-auto mb-4 max-w-[210mm] rounded-lg bg-amber-100 px-4 py-2 text-sm text-amber-900 print:hidden">
          Brouillon : ce document n'a pas de valeur légale tant qu'il n'est pas émis.
        </p>
      )}
      <article className="mx-auto min-h-[297mm] max-w-[210mm] bg-white p-[15mm] text-[13px] leading-relaxed shadow-lg print:min-h-0 print:p-0 print:shadow-none">
        <header className="flex items-start justify-between gap-8">
          <div>
            {seller.logo_url?.startsWith('https://') && <img src={seller.logo_url} alt="" className="mb-3 max-h-16 max-w-48 object-contain" />}
            <p className="text-base font-bold">{seller.name}</p>
            <p className="whitespace-pre-line text-ink-600">{lines(seller.address, seller.city, seller.phone, seller.email)}</p>
          </div>
          <div className="text-right">
            <h1 className="text-2xl font-bold uppercase tracking-wide">{DOCUMENT_KINDS[d.kind]}</h1>
            <p className="font-semibold">{d.number || 'BROUILLON'}</p>
            <p className="text-ink-600">Date : {formatDate(d.issue_date)}</p>
            {d.kind === 'quote' && <p className="text-ink-600">Valable jusqu'au : {formatDate(d.valid_until)}</p>}
            {d.kind === 'invoice' && <p className="text-ink-600">Échéance : {formatDate(d.due_date)}</p>}
            {d.related_document && (
              <p className="text-ink-600">{d.kind === 'credit_note' ? 'Facture annulée' : 'Devis'} : {d.related_document.number}</p>
            )}
          </div>
        </header>

        <section className="mt-8 ml-auto w-1/2 rounded border border-ink-200 p-4">
          <p className="text-xs uppercase text-ink-400">{d.kind === 'quote' ? 'Destinataire' : 'Facturé à'}</p>
          <p className="font-semibold">{customer.name}</p>
          <p className="whitespace-pre-line text-ink-600">
            {lines(customer.company_name !== customer.name && customer.company_name, customer.address, customer.city, customer.email, customer.phone)}
          </p>
        </section>

        <table className="mt-8 w-full border-collapse">
          <thead>
            <tr className="border-b-2 border-ink-800 text-left text-xs uppercase">
              <th className="py-2">Désignation</th>
              <th className="py-2 text-right">Qté</th>
              <th className="py-2 text-right">P.U. HT</th>
              <th className="py-2 text-right">Remise</th>
              <th className="py-2 text-right">TVA</th>
              <th className="py-2 text-right">Total HT</th>
            </tr>
          </thead>
          <tbody>
            {d.lines.map((l) => (
              <tr key={l.id} className="border-b border-ink-100 align-top">
                <td className="py-2 pr-2">{l.description}</td>
                <td className="py-2 text-right whitespace-nowrap">{Number(l.quantity).toLocaleString('fr-FR')} {l.unit}</td>
                <td className="py-2 text-right whitespace-nowrap">{money(l.unit_price)}</td>
                <td className="py-2 text-right">{Number(l.discount_percent) ? `${Number(l.discount_percent)} %` : '—'}</td>
                <td className="py-2 text-right">{Number(l.tax_rate)} %</td>
                <td className="py-2 text-right whitespace-nowrap">{money(l.subtotal)}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <dl className="mt-6 ml-auto w-72 space-y-1">
          <div className="flex justify-between"><dt>Total HT</dt><dd>{money(d.subtotal)}</dd></div>
          {d.tax_breakdown.map((b) => (
            <div key={b.rate} className="flex justify-between text-ink-600"><dt>TVA {b.rate} %</dt><dd>{money(b.amount)}</dd></div>
          ))}
          <div className="flex justify-between border-t-2 border-ink-800 pt-1 text-base font-bold"><dt>Total TTC</dt><dd>{money(d.total)}</dd></div>
          {d.kind === 'invoice' && Number(d.amount_paid) > 0 && (
            <>
              <div className="flex justify-between text-ink-600"><dt>Déjà réglé</dt><dd>{money(d.amount_paid)}</dd></div>
              <div className="flex justify-between font-semibold"><dt>Reste à payer</dt><dd>{money(d.balance_due)}</dd></div>
            </>
          )}
        </dl>

        {d.status === 'cancelled' && <p className="mt-6 font-semibold text-red-700">FACTURE ANNULÉE — motif : {d.cancel_reason}</p>}
        {d.notes && <section className="mt-8"><h2 className="text-xs uppercase text-ink-400">Notes</h2><p className="whitespace-pre-wrap">{d.notes}</p></section>}
        {d.terms && <section className="mt-4"><h2 className="text-xs uppercase text-ink-400">Conditions</h2><p className="whitespace-pre-wrap">{d.terms}</p></section>}
        {seller.bank_details && d.kind === 'invoice' && (
          <section className="mt-4"><h2 className="text-xs uppercase text-ink-400">Règlement</h2><p className="whitespace-pre-wrap">{seller.bank_details}</p></section>
        )}

        <footer className="mt-12 border-t border-ink-200 pt-3 text-center text-xs text-ink-500">
          <p>{[seller.name, seller.registration && `RCCM ${seller.registration}`, seller.tax_id && `N° contribuable ${seller.tax_id}`].filter(Boolean).join(' · ')}</p>
          {seller.footer && <p>{seller.footer}</p>}
        </footer>
      </article>
    </div>
  )
}

export default function DocumentPrintPage() {
  return (
    <ModuleGate modules="billfx" permission="billfx.view">
      <PrintableDocument />
    </ModuleGate>
  )
}
