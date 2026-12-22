/**
 * CountFX côté interface : libellés, contrôle d'équilibre des saisies et utilitaires.
 *
 * Comme pour BillFX, le serveur fait foi : il refuse la validation d'une écriture déséquilibrée,
 * vers un compte inactif ou dans une période clôturée. L'indicateur d'équilibre ci-dessous est un
 * confort de saisie, calculé en arithmétique décimale exacte (BigInt en centimes, jamais de float).
 */
import { toScaled } from './billing.js'

export const ENTRY_STATUS = {
  draft: { label: 'Brouillon', tone: 'neutral' },
  posted: { label: 'Validée', tone: 'success' },
}

export const ENTRY_SOURCES = {
  manual: 'Saisie manuelle',
  expense: 'Dépense',
  billfx: 'BillFX',
  reversal: 'Contre-passation',
}

export const JOURNAL_KINDS = {
  sales: 'Ventes',
  purchases: 'Achats',
  treasury: 'Trésorerie',
  general: 'Opérations diverses',
}

/** Classes du plan comptable (SYSCOHADA simplifié). */
export const ACCOUNT_CLASSES = {
  1: 'Capitaux',
  2: 'Immobilisations',
  3: 'Stocks',
  4: 'Tiers',
  5: 'Trésorerie',
  6: 'Charges',
  7: 'Produits',
  8: 'Autres charges et produits',
  9: 'Analytique',
}

export const UNPOSTED_REASONS = {
  foreign_currency: 'Devise différente de la devise de l’organisation',
  incomplete_payload: 'Montants incohérents ou incomplets',
  original_missing: 'Écriture d’origine introuvable',
}

export const UNPOSTED_EVENTS = {
  'invoice.created': 'Facture émise',
  'credit_note.issued': 'Avoir émis',
  'payment.confirmed': 'Paiement reçu',
  'payment.voided': 'Paiement annulé',
}

export const EXPENSE_METHODS = {
  unpaid: 'Non payée (dette fournisseur)',
  cash: 'Espèces',
  mobile_money: 'Mobile Money',
  bank_transfer: 'Virement',
  card: 'Carte bancaire',
  cheque: 'Chèque',
  other: 'Autre',
}

export const MONTHS = ['Janvier', 'Février', 'Mars', 'Avril', 'Mai', 'Juin', 'Juillet', 'Août', 'Septembre',
  'Octobre', 'Novembre', 'Décembre']

export const accountLabel = (account) => (account ? `${account.code} — ${account.name}` : '')

/* ------------------------------------------------------------------ Saisie d'écriture */
export const emptyEntryLine = () => ({ key: crypto.randomUUID(), account_id: '', label: '', debit: '', credit: '' })

/** Centimes -> "1234.56" (format de l'API). */
export function fromCents(cents) {
  const negative = cents < 0n
  const s = (negative ? -cents : cents).toString().padStart(3, '0')
  return `${negative ? '-' : ''}${s.slice(0, -2)}.${s.slice(-2)}`
}

/**
 * État d'une saisie : totaux débit/crédit, écart, lignes invalides.
 * Une ligne est invalide si un montant n'est pas un nombre positif à 2 décimales au plus,
 * si elle porte à la fois un débit et un crédit, ou un montant sans compte.
 */
export function entryBalance(lines) {
  let debit = 0n
  let credit = 0n
  const invalid = []
  let used = 0
  lines.forEach((line, index) => {
    const d = line.debit === '' || line.debit == null ? 0n : toScaled(line.debit, 2)
    const c = line.credit === '' || line.credit == null ? 0n : toScaled(line.credit, 2)
    if (d === null || c === null || (d > 0n && c > 0n) || ((d > 0n || c > 0n) && !line.account_id)) {
      invalid.push(index)
      return
    }
    if (d > 0n || c > 0n) used += 1
    debit += d
    credit += c
  })
  const difference = debit - credit
  return {
    debit: fromCents(debit),
    credit: fromCents(credit),
    difference: fromCents(difference),
    invalid,
    balanced: invalid.length === 0 && used >= 2 && debit > 0n && difference === 0n,
  }
}

/** Ligne de formulaire -> charge utile de l'API (lignes vides ignorées par l'appelant). */
export const entryLineToPayload = (line) => ({
  account_id: line.account_id,
  label: line.label.trim(),
  debit: line.debit === '' ? '0' : String(line.debit).replace(',', '.'),
  credit: line.credit === '' ? '0' : String(line.credit).replace(',', '.'),
})

export const isBlankLine = (line) => !line.account_id && !line.label.trim() && !line.debit && !line.credit

/* ------------------------------------------------------------------ Fichiers */
/** Propose le téléchargement d'un Blob reçu de l'API (l'URL objet est révoquée aussitôt). */
export function saveBlob(blob, filename) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename || 'export.csv'
  link.rel = 'noopener'
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 0)
}
