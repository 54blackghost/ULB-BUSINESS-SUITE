/**
 * BillFX côté interface : libellés et APERÇU des montants.
 *
 * Les montants faisant foi sont TOUJOURS ceux renvoyés par l'API (le serveur recalcule tout et
 * refuse tout montant envoyé par le client). L'aperçu ci-dessous reproduit exactement les règles
 * du serveur (apps/billfx/money.py) pour que l'utilisateur voie, pendant la saisie, le total qui
 * sera facturé :
 *   - arithmétique décimale exacte (BigInt, jamais de float pour de l'argent) ;
 *   - arrondi au demi supérieur, par ligne, à la précision de la devise (XOF/XAF : à l'unité).
 */

export const DOCUMENT_KINDS = { quote: 'Devis', invoice: 'Facture', credit_note: 'Avoir' }

export const DOCUMENT_STATUS = {
  draft: { label: 'Brouillon', tone: 'neutral' },
  sent: { label: 'Envoyé', tone: 'brand' },
  accepted: { label: 'Accepté', tone: 'success' },
  declined: { label: 'Refusé', tone: 'danger' },
  issued: { label: 'Émise', tone: 'brand' },
  partially_paid: { label: 'Partiellement payée', tone: 'warning' },
  paid: { label: 'Payée', tone: 'success' },
  cancelled: { label: 'Annulée', tone: 'neutral' },
}

export const PAYMENT_METHODS = {
  cash: 'Espèces',
  mobile_money: 'Mobile Money',
  bank_transfer: 'Virement',
  card: 'Carte bancaire',
  cheque: 'Chèque',
  other: 'Autre',
}

/** Statut affiché : « En retard » et « Expiré » sont calculés par l'API (is_overdue / is_expired). */
export function documentStatus(doc) {
  if (doc.is_overdue) return { label: 'En retard', tone: 'danger' }
  if (doc.is_expired) return { label: 'Expiré', tone: 'warning' }
  return DOCUMENT_STATUS[doc.status] ?? { label: doc.status, tone: 'neutral' }
}

export const documentTitle = (doc) => `${DOCUMENT_KINDS[doc.kind] ?? 'Document'} ${doc.number || '(brouillon)'}`

/* ------------------------------------------------------------------ Aperçu des montants */
export const ZERO_DECIMAL_CURRENCIES = new Set(['XOF', 'XAF', 'GNF', 'KMF', 'RWF', 'BIF', 'DJF', 'UGX', 'JPY', 'KRW',
  'VND', 'CLP', 'PYG', 'ISK'])

/** "12.5" -> 12500n avec decimals=3. Renvoie null si la saisie n'est pas un nombre positif valide. */
export function toScaled(value, decimals) {
  const s = String(value ?? '').trim().replace(',', '.')
  const m = /^(\d{1,15})(?:\.(\d*))?$/.exec(s)
  if (!m) return null
  const fraction = (m[2] ?? '')
  if (fraction.length > decimals) return null // le serveur refuserait aussi
  return BigInt(m[1] + fraction.padEnd(decimals, '0'))
}

/** Division entière arrondie au demi supérieur (valeurs positives). */
const divRound = (n, d) => (n * 2n + d) / (2n * d)

function fromUnits(units, currency) {
  if (ZERO_DECIMAL_CURRENCIES.has(currency)) return `${units}.00`
  const s = units.toString().padStart(3, '0')
  return `${s.slice(0, -2)}.${s.slice(-2)}`
}

/**
 * Calcule une ligne comme le serveur. Montants renvoyés en chaînes "1234.00" (format de l'API),
 * ou null si la ligne est incomplète / invalide.
 */
export function computeLine({ quantity, unit_price, discount_percent = '0', tax_rate = '0' }, currency) {
  const qty = toScaled(quantity, 3) // millièmes
  const price = toScaled(unit_price, 2) // centimes
  const discount = toScaled(discount_percent || '0', 2) // centièmes de %
  const tax = toScaled(tax_rate || '0', 2)
  if (qty === null || price === null || discount === null || tax === null) return null
  if (discount > 10000n || tax > 10000n) return null
  // qty(1e-3) * prix(1e-2) * (100 % - remise)(1e-4)  =>  unité 1e-9 de devise
  const exact = qty * price * (10000n - discount)
  const perUnit = ZERO_DECIMAL_CURRENCIES.has(currency) ? 1_000_000_000n : 10_000_000n
  const subtotal = divRound(exact, perUnit)
  const taxAmount = divRound(subtotal * tax, 10000n)
  return {
    subtotal: fromUnits(subtotal, currency),
    tax_amount: fromUnits(taxAmount, currency),
    total: fromUnits(subtotal + taxAmount, currency),
    _units: [subtotal, taxAmount],
  }
}

export function computeTotals(lines, currency) {
  let subtotal = 0n
  let tax = 0n
  for (const line of lines) {
    const c = computeLine(line, currency)
    if (!c) return null
    subtotal += c._units[0]
    tax += c._units[1]
  }
  return { subtotal: fromUnits(subtotal, currency), tax_total: fromUnits(tax, currency), total: fromUnits(subtotal + tax, currency) }
}

/** Ligne vide de l'éditeur (taux par défaut issu des paramètres de facturation). */
export const emptyLine = (taxRate = '0') => ({
  key: crypto.randomUUID(),
  product_id: null,
  description: '',
  quantity: '1',
  unit: '',
  unit_price: '',
  discount_percent: '0',
  tax_rate: String(taxRate),
})

/** Ligne de l'éditeur -> charge utile de l'API (sans clé locale ni montants calculés). */
export const lineToPayload = ({ product_id, description, quantity, unit, unit_price, discount_percent, tax_rate }) => ({
  product_id: product_id || null,
  description,
  quantity: String(quantity),
  unit,
  unit_price: String(unit_price),
  discount_percent: String(discount_percent || '0'),
  tax_rate: String(tax_rate || '0'),
})

/** Date du jour (AAAA-MM-JJ, heure locale) pour les champs <input type="date">. */
export function todayInput(now = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}
