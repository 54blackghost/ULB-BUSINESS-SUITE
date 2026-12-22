/** Présentation visuelle des logiciels FX (les données viennent de l'API). */
import { Boxes, Calculator, Clock, Inbox, Megaphone, Receipt, Send, Target } from 'lucide-react'
import { createElement } from 'react'

const ICONS = {
  megaphone: Megaphone,
  send: Send,
  inbox: Inbox,
  target: Target,
  receipt: Receipt,
  calculator: Calculator,
  clock: Clock,
}

/** Icône d'un logiciel à partir de son code d'icône (valeur inconnue => icône générique). */
export function ModuleIcon({ icon, ...props }) {
  return createElement(ICONS[icon] ?? Boxes, { 'aria-hidden': true, ...props })
}

export const MODULE_STATUS = {
  available: { label: 'Disponible', tone: 'success' },
  beta: { label: 'Bêta', tone: 'brand' },
  coming_soon: { label: 'Bientôt', tone: 'neutral' },
}
