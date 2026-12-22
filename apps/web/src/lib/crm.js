/**
 * Libellés et utilitaires partagés par Contacts, RelanceFX et TeamBox.
 * Les valeurs (codes) sont celles de l'API ; seuls les libellés sont définis ici.
 */

export const CONTACT_KINDS = { person: 'Particulier', company: 'Entreprise' }

export const CONTACT_SOURCES = {
  manual: 'Saisie manuelle',
  teambox: 'TeamBox',
  relancefx: 'RelanceFX',
  website: 'Site web',
  referral: 'Recommandation',
  ads: 'Publicité',
  import: 'Import',
  other: 'Autre',
}

export const LEAD_SOURCES = {
  manual: 'Saisie manuelle',
  teambox: 'TeamBox',
  website: 'Site web',
  referral: 'Recommandation',
  ads: 'Publicité',
  campaign: 'Campagne',
  other: 'Autre',
}

export const LEAD_STATUS = {
  open: { label: 'En cours', tone: 'brand' },
  won: { label: 'Gagnée', tone: 'success' },
  lost: { label: 'Perdue', tone: 'danger' },
}

export const STAGE_KINDS = { open: 'En cours', won: 'Gagné', lost: 'Perdu' }

export const FOLLOWUP_KINDS = {
  call: 'Appel',
  email: 'E-mail',
  whatsapp: 'WhatsApp',
  meeting: 'Rendez-vous',
  task: 'Tâche',
}

export const FOLLOWUP_SCOPES = {
  open: 'À faire',
  overdue: 'En retard',
  today: "Aujourd'hui",
  upcoming: 'À venir',
  done: 'Terminées',
}

export const ACTIVITY_LABELS = {
  created: 'a créé l’opportunité',
  note: 'a ajouté une note',
  stage_changed: 'a changé l’étape',
  won: 'a marqué l’opportunité gagnée',
  lost: 'a marqué l’opportunité perdue',
  assigned: 'a changé le responsable',
  followup_done: 'a terminé une relance',
}

export const CHANNELS = {
  whatsapp: 'WhatsApp',
  email: 'E-mail',
  phone: 'Téléphone',
  sms: 'SMS',
  website: 'Site web',
  facebook: 'Facebook',
  instagram: 'Instagram',
}

export const CONVERSATION_STATUS = {
  open: { label: 'Ouverte', tone: 'brand' },
  pending: { label: 'En attente client', tone: 'warning' },
  closed: { label: 'Fermée', tone: 'neutral' },
}

export const toOptions = (labels) => Object.entries(labels).map(([value, label]) => ({ value, label }))

/** Nom affichable d'un utilisateur public (UserPublicSerializer). */
export const userName = (user) => (user ? user.full_name || user.email : 'Non assigné')

/**
 * Liens de contact sûrs : seuls les schémas mailto/tel/wa.me sont produits, à partir de
 * valeurs nettoyées (jamais de href construit sur une saisie brute).
 */
export function phoneHref(value) {
  const digits = String(value ?? '').replace(/[^\d+]/g, '')
  return /^\+?\d{6,20}$/.test(digits) ? `tel:${digits}` : null
}

export function whatsappHref(value) {
  const digits = String(value ?? '').replace(/\D/g, '')
  return /^\d{6,20}$/.test(digits) ? `https://wa.me/${digits}` : null
}

export function mailHref(value) {
  const email = String(value ?? '').trim()
  return /^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/.test(email) ? `mailto:${email}` : null
}

/** Date/heure locale (input datetime-local) -> ISO 8601 avec fuseau, attendu par l'API. */
export function localInputToIso(value) {
  if (!value) return null
  const d = new Date(value)
  return Number.isNaN(d.getTime()) ? null : d.toISOString()
}

/** Valeur par défaut d'un champ datetime-local : demain 09:00, heure locale. */
export function tomorrowMorningInput(now = new Date()) {
  const d = new Date(now)
  d.setDate(d.getDate() + 1)
  d.setHours(9, 0, 0, 0)
  const pad = (n) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`
}

/** Supprime les champs vides d'un formulaire (l'API strict refuse les "" sur certains champs). */
export function compact(data) {
  return Object.fromEntries(Object.entries(data).filter(([, v]) => v !== '' && v !== undefined && v !== null))
}

export const isOverdue = (followup, now = Date.now()) => !followup.done_at && new Date(followup.due_at).getTime() < now
