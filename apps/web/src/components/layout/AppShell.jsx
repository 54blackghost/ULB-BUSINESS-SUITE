/**
 * Structure de l'application connectée : navigation latérale + barre supérieure.
 */
import { UserButton, useUser } from '@clerk/react'
import { useQuery } from '@tanstack/react-query'
import {
  Activity,
  AppWindow,
  Bell,
  ChevronsUpDown,
  Contact,
  CreditCard,
  LayoutDashboard,
  LifeBuoy,
  Menu,
  Moon,
  Plug,
  Plus,
  Settings,
  ShieldAlert,
  ShieldCheck,
  Sun,
  Users,
  X,
} from 'lucide-react'
import { useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'

import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { useTheme } from '../../context/ThemeContext.jsx'
import { useMe } from '../../lib/hooks.js'
import { ModuleIcon } from '../../lib/modules.jsx'
import { Avatar } from '../ui/index.jsx'
import { useUsableModules } from './ModuleGate.jsx'

const NAV = [
  { section: null, items: [{ to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard }] },
  {
    section: 'Mon espace',
    items: [
      { to: '/team', label: 'Équipe', icon: Users, permission: 'members.view' },
      { to: '/settings', label: 'Paramètres', icon: Settings },
      { to: '/activity', label: 'Activité', icon: Activity, permission: 'audit.view' },
      { to: '/account/security', label: 'Sécurité du compte', icon: ShieldCheck },
    ],
  },
  {
    section: 'Plateforme',
    items: [
      { to: '/applications', label: 'Mes applications', icon: AppWindow, permission: 'modules.view' },
      { to: '/integrations', label: 'Intégrations', icon: Plug, permission: 'integrations.view' },
      { to: '/billing', label: 'Abonnement', icon: CreditCard, permission: 'subscriptions.view' },
    ],
  },
]

/** Logiciels FX disposant d'un espace dans l'application (code -> route + permission d'accès). */
const MODULE_APPS = {
  relancefx: { to: '/apps/relancefx', permission: 'relancefx.view' },
  teambox: { to: '/apps/teambox', permission: 'teambox.view' },
  billfx: { to: '/apps/billfx', permission: 'billfx.view' },
  countfx: { to: '/apps/countfx', permission: 'countfx.view' },
  screentimefx: { to: '/apps/screentimefx', permission: 'screentimefx.view' },
}

/** Section « Mes logiciels » : uniquement les logiciels actifs ET accessibles au rôle. */
function useSoftwareNav() {
  const { can } = useOrganization()
  const { data, has } = useUsableModules()
  const items = (data ?? [])
    .filter((m) => MODULE_APPS[m.code] && has(m.code) && can(MODULE_APPS[m.code].permission))
    .map((m) => ({
      to: MODULE_APPS[m.code].to,
      label: m.name,
      moduleIcon: m.icon,
    }))
  if ((has('relancefx') || has('teambox') || has('billfx')) && can('contacts.view')) {
    items.push({ to: '/contacts', label: 'Contacts', icon: Contact })
  }
  return items.length ? [{ section: 'Mes logiciels', items }] : []
}

function Logo() {
  return (
    <Link to="/dashboard" className="flex items-center gap-2.5 px-2">
      <img src="/favicon.svg" alt="" className="size-8" />
      <span className="leading-tight">
        <span className="block text-sm font-bold tracking-tight text-white">ULB</span>
        <span className="block text-[11px] text-ink-300">Business Suite</span>
      </span>
    </Link>
  )
}

function OrganizationSwitcher() {
  const { memberships, organization, role, switchOrganization } = useOrganization()
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        aria-haspopup="listbox"
        className="flex w-full items-center gap-2 rounded-lg bg-ink-800 px-3 py-2 text-left ring-1 ring-ink-700 hover:bg-ink-700"
      >
        <Avatar name={organization?.name} src={organization?.logo_url} size="sm" />
        <span className="min-w-0 flex-1">
          <span className="block truncate text-sm font-medium text-white">{organization?.name}</span>
          <span className="block text-[11px] text-ink-300">{role?.name}</span>
        </span>
        <ChevronsUpDown className="size-4 text-ink-400" aria-hidden />
      </button>
      {open && (
        <div className="absolute inset-x-0 z-20 mt-1 rounded-lg bg-ink-800 p-1 shadow-xl ring-1 ring-ink-700" role="listbox">
          {memberships.map((m) => (
            <button
              key={m.organization.id}
              type="button"
              role="option"
              aria-selected={m.organization.id === organization?.id}
              onClick={() => {
                switchOrganization(m.organization.id)
                setOpen(false)
                navigate('/dashboard')
              }}
              className="flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm text-ink-100 hover:bg-ink-700"
            >
              <Avatar name={m.organization.name} src={m.organization.logo_url} size="sm" />
              <span className="truncate">{m.organization.name}</span>
            </button>
          ))}
          <Link
            to="/organizations/new"
            onClick={() => setOpen(false)}
            className="mt-1 flex items-center gap-2 rounded-md border-t border-ink-700 px-2 py-2 text-sm text-brand-400 hover:bg-ink-700"
          >
            <Plus className="size-4" aria-hidden /> Nouvelle organisation
          </Link>
        </div>
      )}
    </div>
  )
}

/** Visible uniquement pour l'équipe ULB (indication du serveur ; l'API revérifie tout). */
export function PlatformConsoleLink() {
  const me = useMe()
  if (!me.data?.platform_role) return null
  return (
    <Link
      to="/platform"
      className="flex items-center gap-3 rounded-lg bg-ink-800 px-3 py-2 text-sm font-medium text-brand-400 ring-1 ring-ink-700 hover:bg-ink-700"
    >
      <ShieldCheck className="size-4" aria-hidden /> Console ULB
    </Link>
  )
}

const BANNER_KEY = 'ulb.mfaBannerDismissed'

/** Invite à activer la 2FA tant qu'elle ne l'est pas (masquable pour la session). */
function MfaBanner() {
  const { user } = useUser()
  const [dismissed, setDismissed] = useState(() => {
    try {
      return sessionStorage.getItem(BANNER_KEY) === '1'
    } catch {
      return false
    }
  })
  if (!user || user.twoFactorEnabled || dismissed) return null
  return (
    <div className="mb-6 flex items-center gap-3 rounded-xl bg-amber-50 px-4 py-3 text-sm text-amber-900 ring-1 ring-amber-200 dark:bg-amber-500/10 dark:text-amber-200 dark:ring-amber-500/30">
      <ShieldAlert className="size-5 shrink-0" aria-hidden />
      <p className="flex-1">
        Protégez votre compte : activez la <strong>double authentification</strong>. Un mot de passe volé ne suffira plus
        pour accéder à vos données.
      </p>
      <Link to="/account/security" className="font-medium underline">Activer</Link>
      <button
        type="button"
        className="rounded p-1 hover:bg-amber-100 dark:hover:bg-amber-500/20"
        aria-label="Masquer"
        onClick={() => {
          setDismissed(true)
          try {
            sessionStorage.setItem(BANNER_KEY, '1')
          } catch {
            /* ignore */
          }
        }}
      >
        <X className="size-4" />
      </button>
    </div>
  )
}

function Sidebar({ onNavigate }) {
  const { can } = useOrganization()
  const software = useSoftwareNav()
  const groups = [NAV[0], ...software, ...NAV.slice(1)]
  return (
    <nav className="flex h-full flex-col gap-6 bg-ink-900 px-3 py-5" aria-label="Navigation principale">
      <Logo />
      <OrganizationSwitcher />
      <div className="flex-1 space-y-5 overflow-y-auto">
        {groups.map((group) => {
          const items = group.items.filter((i) => !i.permission || can(i.permission))
          if (!items.length) return null
          return (
            <div key={group.section ?? 'root'}>
              {group.section && (
                <p className="mb-1 px-3 text-[11px] font-semibold uppercase tracking-wider text-ink-400">{group.section}</p>
              )}
              {items.map(({ to, label, icon: Icon, moduleIcon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={onNavigate}
                  className={({ isActive }) =>
                    `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                      isActive ? 'bg-brand-500 font-medium text-ink-900' : 'text-ink-300 hover:bg-ink-800 hover:text-white'
                    }`
                  }
                >
                  {moduleIcon ? <ModuleIcon icon={moduleIcon} className="size-4" /> : <Icon className="size-4" aria-hidden />}
                  {label}
                </NavLink>
              ))}
            </div>
          )
        })}
      </div>
      <PlatformConsoleLink />
      <a
        href="mailto:support@ulb.africa"
        className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-ink-300 hover:bg-ink-800 hover:text-white"
      >
        <LifeBuoy className="size-4" aria-hidden /> Aide & support
      </a>
    </nav>
  )
}

function Topbar({ onMenu }) {
  const api = useApi()
  const { dark, toggle } = useTheme()
  const { data } = useQuery({ queryKey: ['notifications', 'count'], queryFn: () => api.notifications(1), refetchInterval: 60_000 })
  const unread = data?.unread_count ?? 0

  return (
    <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b border-ink-100 bg-white/80 px-4 backdrop-blur lg:px-8 dark:border-ink-800 dark:bg-ink-950/80">
      <button type="button" className="rounded-lg p-2 lg:hidden" onClick={onMenu} aria-label="Ouvrir le menu">
        <Menu className="size-5" />
      </button>
      <div className="flex-1" />
      <button
        type="button"
        onClick={toggle}
        className="rounded-lg p-2 text-ink-500 hover:bg-ink-100 dark:hover:bg-ink-800"
        aria-label={dark ? 'Passer au thème clair' : 'Passer au thème sombre'}
      >
        {dark ? <Sun className="size-5" /> : <Moon className="size-5" />}
      </button>
      <Link
        to="/notifications"
        className="relative rounded-lg p-2 text-ink-500 hover:bg-ink-100 dark:hover:bg-ink-800"
        aria-label={`Notifications (${unread} non lues)`}
      >
        <Bell className="size-5" />
        {unread > 0 && (
          <span className="absolute right-1 top-1 flex size-4 items-center justify-center rounded-full bg-brand-500 text-[10px] font-bold text-ink-900">
            {unread > 9 ? '9+' : unread}
          </span>
        )}
      </Link>
      <UserButton />
    </header>
  )
}

export function AppShell() {
  const [mobileOpen, setMobileOpen] = useState(false)
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <aside className="hidden lg:sticky lg:top-0 lg:block lg:h-screen">
        <Sidebar />
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-30 lg:hidden">
          <button type="button" className="absolute inset-0 bg-ink-950/60" onClick={() => setMobileOpen(false)} aria-label="Fermer le menu" />
          <aside className="relative h-full w-72">
            <Sidebar onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}
      <div className="min-w-0">
        <Topbar onMenu={() => setMobileOpen(true)} />
        <main className="mx-auto max-w-6xl px-4 py-8 lg:px-8">
          <MfaBanner />
          <Outlet />
        </main>
      </div>
    </div>
  )
}

