/**
 * Design system ULB — composants de base.
 * Tous les textes sont rendus par React (échappement automatique) : aucune injection HTML.
 */
import { AlertTriangle, Inbox, Loader2, ShieldCheck, X } from 'lucide-react'
import { useEffect, useId, useRef } from 'react'
import { Link } from 'react-router'

const cx = (...classes) => classes.filter(Boolean).join(' ')

/* ------------------------------------------------------------------ Button */
const BUTTON_VARIANTS = {
  primary: 'bg-brand-500 text-ink-900 hover:bg-brand-400 shadow-sm',
  secondary:
    'bg-white text-ink-800 ring-1 ring-ink-200 hover:bg-ink-50 dark:bg-ink-800 dark:text-ink-100 dark:ring-ink-700 dark:hover:bg-ink-700',
  ghost: 'text-ink-600 hover:bg-ink-100 dark:text-ink-300 dark:hover:bg-ink-800',
  danger: 'bg-red-600 text-white hover:bg-red-500',
}

export function Button({ variant = 'primary', size = 'md', loading = false, icon: Icon, className, children, ...props }) {
  return (
    <button
      type="button"
      {...props}
      disabled={props.disabled || loading}
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-50',
        size === 'sm' ? 'h-8 px-3 text-sm' : 'h-10 px-4 text-sm',
        BUTTON_VARIANTS[variant],
        className,
      )}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : Icon && <Icon className="size-4" aria-hidden />}
      {children}
    </button>
  )
}

/* ------------------------------------------------------------------ Field / Input / Select */
const inputClass =
  'block w-full rounded-lg border-0 bg-white px-3 py-2 text-sm text-ink-900 ring-1 ring-ink-200 placeholder:text-ink-300 focus:ring-2 focus:ring-brand-500 focus:outline-none dark:bg-ink-900 dark:text-ink-100 dark:ring-ink-700'

export function Field({ label, error, hint, children }) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="block text-sm font-medium text-ink-700 dark:text-ink-200">
        {label}
      </label>
      {children(id, error ? `${id}-error` : undefined)}
      {hint && !error && <p className="text-xs text-ink-400">{hint}</p>}
      {error && (
        <p id={`${id}-error`} className="text-xs text-red-600 dark:text-red-400" role="alert">
          {error}
        </p>
      )}
    </div>
  )
}

export function Input({ label, error, hint, ...props }) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(id, describedBy) => (
        <input id={id} aria-invalid={!!error} aria-describedby={describedBy} className={inputClass} {...props} />
      )}
    </Field>
  )
}

export function Select({ label, error, hint, options, ...props }) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(id, describedBy) => (
        <select id={id} aria-invalid={!!error} aria-describedby={describedBy} className={inputClass} {...props}>
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
}

/* ------------------------------------------------------------------ Card / Badge */
export function Card({ className, children, ...props }) {
  return (
    <div
      className={cx('rounded-xl bg-white p-5 ring-1 ring-ink-100 dark:bg-ink-900 dark:ring-ink-800', className)}
      {...props}
    >
      {children}
    </div>
  )
}

const BADGE_TONES = {
  neutral: 'bg-ink-100 text-ink-600 dark:bg-ink-800 dark:text-ink-300',
  brand: 'bg-brand-100 text-brand-800 dark:bg-brand-500/15 dark:text-brand-300',
  success: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300',
  warning: 'bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  danger: 'bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300',
}

export function Badge({ tone = 'neutral', children }) {
  return (
    <span className={cx('inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium', BADGE_TONES[tone])}>
      {children}
    </span>
  )
}

/* ------------------------------------------------------------------ PageHeader / StatCard */
export function PageHeader({ title, description, actions }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description && <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">{description}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  )
}

export function StatCard({ label, value, hint, icon: Icon }) {
  return (
    <Card>
      <div className="flex items-start justify-between">
        <p className="text-sm text-ink-500 dark:text-ink-400">{label}</p>
        {Icon && (
          <span className="rounded-lg bg-brand-50 p-2 text-brand-600 dark:bg-brand-500/10 dark:text-brand-400">
            <Icon className="size-4" aria-hidden />
          </span>
        )}
      </div>
      <p className="mt-2 text-3xl font-semibold tracking-tight">{value}</p>
      {hint && <p className="mt-1 text-xs text-ink-400">{hint}</p>}
    </Card>
  )
}

/* ------------------------------------------------------------------ États */
export function LoadingState({ label = 'Chargement…' }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-ink-400" role="status">
      <Loader2 className="size-5 animate-spin" aria-hidden /> {label}
    </div>
  )
}

export function EmptyState({ icon: Icon = Inbox, title, description, action }) {
  return (
    <div className="flex flex-col items-center justify-center py-14 text-center">
      <span className="rounded-full bg-ink-100 p-3 text-ink-400 dark:bg-ink-800">
        <Icon className="size-6" aria-hidden />
      </span>
      <p className="mt-4 font-medium">{title}</p>
      {description && <p className="mt-1 max-w-sm text-sm text-ink-500 dark:text-ink-400">{description}</p>}
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}

/** La 2FA est exigée (par l'organisation, la plateforme ou la console ULB). */
export function MfaRequiredState({ description }) {
  return (
    <div className="flex flex-col items-center justify-center py-14 text-center" role="alert">
      <span className="rounded-full bg-brand-100 p-3 text-brand-700 dark:bg-brand-500/15 dark:text-brand-300">
        <ShieldCheck className="size-6" aria-hidden />
      </span>
      <p className="mt-4 font-medium">Double authentification requise</p>
      <p className="mt-1 max-w-md text-sm text-ink-500 dark:text-ink-400">
        {description ??
          "Cet espace exige un second facteur (application d'authentification). Activez-le dans la sécurité de votre compte, puis confirmez-le."}
      </p>
      <Link to="/account/security" className="mt-5">
        <Button icon={ShieldCheck}>Configurer la double authentification</Button>
      </Link>
    </div>
  )
}

export function ErrorState({ error, onRetry }) {
  if (error?.code === 'mfa_required') return <MfaRequiredState />
  return (
    <div className="flex flex-col items-center justify-center py-14 text-center" role="alert">
      <span className="rounded-full bg-red-100 p-3 text-red-600 dark:bg-red-500/15">
        <AlertTriangle className="size-6" aria-hidden />
      </span>
      <p className="mt-4 font-medium">{error?.userMessage ?? 'Une erreur est survenue.'}</p>
      {error?.requestId && <p className="mt-1 text-xs text-ink-400">Référence support : {error.requestId}</p>}
      {onRetry && (
        <Button variant="secondary" className="mt-5" onClick={onRetry}>
          Réessayer
        </Button>
      )}
    </div>
  )
}

export function Alert({ tone = 'danger', children }) {
  const tones = {
    danger: 'bg-red-50 text-red-700 ring-red-200 dark:bg-red-500/10 dark:text-red-300 dark:ring-red-500/30',
    success:
      'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-500/10 dark:text-emerald-300 dark:ring-emerald-500/30',
    info: 'bg-brand-50 text-brand-800 ring-brand-200 dark:bg-brand-500/10 dark:text-brand-300 dark:ring-brand-500/30',
  }
  return (
    <div className={cx('rounded-lg px-4 py-3 text-sm ring-1', tones[tone])} role={tone === 'danger' ? 'alert' : 'status'}>
      {children}
    </div>
  )
}

/* ------------------------------------------------------------------ Modal (dialog natif accessible) */
export function Modal({ open, onClose, title, children, footer }) {
  const ref = useRef(null)
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])

  return (
    <dialog
      ref={ref}
      onClose={onClose}
      onCancel={onClose}
      className="m-auto w-full max-w-lg rounded-2xl bg-white p-0 text-ink-900 shadow-2xl backdrop:bg-ink-950/60 dark:bg-ink-900 dark:text-ink-100"
    >
      {open && (
        <div className="p-6">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold">{title}</h2>
            <button type="button" onClick={onClose} className="rounded p-1 text-ink-400 hover:text-ink-700" aria-label="Fermer">
              <X className="size-5" />
            </button>
          </div>
          {children}
          {footer && <div className="mt-6 flex justify-end gap-2">{footer}</div>}
        </div>
      )}
    </dialog>
  )
}

/* ------------------------------------------------------------------ DataTable */
export function DataTable({ columns, rows, rowKey = 'id', empty }) {
  if (!rows?.length) return empty ?? null
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-ink-100 text-xs uppercase tracking-wide text-ink-400 dark:border-ink-800">
            {columns.map((c) => (
              <th key={c.key} className={cx('px-3 py-2.5 font-medium', c.className)}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-ink-100 dark:divide-ink-800">
          {rows.map((row) => (
            <tr key={row[rowKey]} className="hover:bg-ink-50/60 dark:hover:bg-ink-800/40">
              {columns.map((c) => (
                <td key={c.key} className={cx('px-3 py-3', c.className)}>
                  {c.render ? c.render(row) : row[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/* ------------------------------------------------------------------ Avatar */
export function Avatar({ name, src, size = 'md' }) {
  const initials = (name || '?')
    .split(/[\s@.]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((p) => p[0].toUpperCase())
    .join('')
  const dim = size === 'sm' ? 'size-7 text-xs' : 'size-9 text-sm'
  // Seules les images https sont affichées (pas de schéma javascript:/data: arbitraire).
  if (src && src.startsWith('https://')) {
    return <img src={src} alt="" className={cx(dim, 'rounded-full object-cover')} referrerPolicy="no-referrer" />
  }
  return (
    <span className={cx(dim, 'inline-flex items-center justify-center rounded-full bg-brand-100 font-semibold text-brand-800')}>
      {initials}
    </span>
  )
}

/* ------------------------------------------------------------------ Textarea */
export function Textarea({ label, error, hint, rows = 3, ...props }) {
  return (
    <Field label={label} error={error} hint={hint}>
      {(id, describedBy) => (
        <textarea id={id} rows={rows} aria-invalid={!!error} aria-describedby={describedBy} className={inputClass} {...props} />
      )}
    </Field>
  )
}

/* ------------------------------------------------------------------ Tabs (navigation par liens) */
export function TabLinks({ tabs, NavLinkComponent }) {
  return (
    <nav className="mb-6 flex gap-1 overflow-x-auto border-b border-ink-100 dark:border-ink-800" aria-label="Sections">
      {tabs.map((t) => (
        <NavLinkComponent
          key={t.to}
          to={t.to}
          end={t.end}
          className={({ isActive }) =>
            cx(
              '-mb-px whitespace-nowrap border-b-2 px-3 py-2 text-sm font-medium',
              isActive
                ? 'border-brand-500 text-ink-900 dark:text-white'
                : 'border-transparent text-ink-500 hover:text-ink-800 dark:hover:text-ink-200',
            )
          }
        >
          {t.label}
        </NavLinkComponent>
      ))}
    </nav>
  )
}

/* ------------------------------------------------------------------ Pagination (réponses DRF paginées) */
export function Pagination({ page, data, onPage }) {
  if (!data || (!data.next && !data.previous)) return null
  return (
    <div className="mt-4 flex items-center justify-between text-sm text-ink-500">
      <span>{data.count} résultat(s)</span>
      <div className="flex gap-2">
        <Button size="sm" variant="secondary" disabled={!data.previous} onClick={() => onPage(page - 1)}>Précédent</Button>
        <Button size="sm" variant="secondary" disabled={!data.next} onClick={() => onPage(page + 1)}>Suivant</Button>
      </div>
    </div>
  )
}
