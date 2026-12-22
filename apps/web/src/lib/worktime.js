/**
 * ScreenTimeFX côté interface : libellés, saisie et affichage des durées, semaines.
 *
 * Les durées circulent en MINUTES entières (format de l'API). Le serveur reste juge des règles
 * (24 h par jour, verrouillage des temps anciens, auteur seul) ; ces fonctions ne servent qu'au confort.
 */

export const TASK_STATUS = {
  todo: { label: 'À faire', tone: 'neutral' },
  in_progress: { label: 'En cours', tone: 'brand' },
  review: { label: 'À valider', tone: 'warning' },
  done: { label: 'Terminée', tone: 'success' },
}
export const TASK_STATUS_ORDER = ['todo', 'in_progress', 'review', 'done']

export const TASK_PRIORITY = {
  low: { label: 'Basse', tone: 'neutral' },
  normal: { label: 'Normale', tone: 'neutral' },
  high: { label: 'Haute', tone: 'warning' },
  urgent: { label: 'Urgente', tone: 'danger' },
}

export const PROJECT_COLORS = ['#6366f1', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#ec4899', '#8b5cf6', '#64748b']

export const MAX_DAY_MINUTES = 24 * 60

/**
 * "1h30", "1 h", "45m", "45", "1:15", "1,5h" ou "1.5" -> minutes (entier), sinon null.
 * Un nombre entier seul est compris en minutes ; un nombre décimal, en heures.
 */
export function parseDuration(input) {
  const s = String(input ?? '').trim().toLowerCase().replace(/\s+/g, '')
  if (!s) return null
  let minutes = null
  let m
  if ((m = /^(\d{1,2}):([0-5]\d)$/.exec(s))) minutes = Number(m[1]) * 60 + Number(m[2])
  else if ((m = /^(\d{1,2})h(?:([0-5]?\d)(?:m|min)?)?$/.exec(s))) minutes = Number(m[1]) * 60 + Number(m[2] ?? 0)
  else if ((m = /^(\d{1,4})(?:m|min)?$/.exec(s))) minutes = Number(m[1])
  else if ((m = /^(\d{1,2})[.,](\d{1,2})h?$/.exec(s))) minutes = Math.round(Number(`${m[1]}.${m[2]}`) * 60)
  if (minutes === null || minutes < 1 || minutes > MAX_DAY_MINUTES) return null
  return minutes
}

/** 0 -> "0 min", 45 -> "45 min", 60 -> "1 h", 90 -> "1 h 30". */
export function formatDuration(minutes) {
  const total = Math.max(0, Math.round(Number(minutes) || 0))
  const h = Math.floor(total / 60)
  const m = total % 60
  if (!h) return `${m} min`
  return m ? `${h} h ${String(m).padStart(2, '0')}` : `${h} h`
}

/** Durée écoulée depuis un instant ISO, au format "hh:mm:ss". */
export function elapsed(startedAt, now = Date.now()) {
  const seconds = Math.max(0, Math.floor((now - new Date(startedAt).getTime()) / 1000))
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(Math.floor(seconds / 3600))}:${pad(Math.floor((seconds % 3600) / 60))}:${pad(seconds % 60)}`
}

/* ------------------------------------------------------------------ Dates (AAAA-MM-JJ, sans fuseau) */
const parseDay = (iso) => {
  const [y, mo, d] = iso.split('-').map(Number)
  return new Date(Date.UTC(y, mo - 1, d))
}
const toIso = (date) => date.toISOString().slice(0, 10)

export function addDays(iso, days) {
  const date = parseDay(iso)
  date.setUTCDate(date.getUTCDate() + days)
  return toIso(date)
}

/** Lundi de la semaine contenant `iso`. */
export function weekStart(iso) {
  const day = parseDay(iso).getUTCDay() // 0 = dimanche
  return addDays(iso, day === 0 ? -6 : 1 - day)
}

const dayFmt = new Intl.DateTimeFormat('fr-FR', { weekday: 'short', day: 'numeric', timeZone: 'UTC' })
export const dayLabel = (iso) => dayFmt.format(parseDay(iso))

/** Taux d'occupation (0 à 100+) pour les barres de charge ; null si pas de capacité. */
export const loadPercent = (minutes, capacity) => (capacity > 0 ? Math.round((minutes / capacity) * 100) : null)
