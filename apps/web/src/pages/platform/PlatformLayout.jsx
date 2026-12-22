/**
 * Console d'administration ULB : structure, garde d'accès et contexte des droits.
 *
 * La garde améliore l'expérience mais N'EST PAS la sécurité : chaque route /platform
 * de l'API vérifie elle-même l'appartenance à l'équipe ULB, la 2FA et le rôle.
 * Un non-membre reçoit 404 du serveur : on affiche alors une page introuvable.
 */
import { UserButton } from '@clerk/react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft, Building2, LayoutDashboard, Menu, ScrollText, ShieldCheck, UserCog, Users } from 'lucide-react'
import { createContext, useContext, useMemo, useState } from 'react'
import { Link, NavLink, Outlet } from 'react-router'

import { Badge, ErrorState, LoadingState, MfaRequiredState } from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'

const PlatformContext = createContext(null)

export function usePlatform() {
  const value = useContext(PlatformContext)
  if (!value) throw new Error('usePlatform doit être utilisé dans la console ULB')
  return value
}

const NAV = [
  { to: '/platform', end: true, label: "Vue d'ensemble", icon: LayoutDashboard, permission: 'platform.overview.view' },
  { to: '/platform/organizations', label: 'Organisations', icon: Building2, permission: 'platform.organizations.view' },
  { to: '/platform/users', label: 'Utilisateurs', icon: Users, permission: 'platform.users.view' },
  { to: '/platform/team', label: 'Équipe ULB', icon: UserCog, permission: 'platform.staff.view' },
  { to: '/platform/audit', label: "Journal d'audit", icon: ScrollText, permission: 'platform.audit.view' },
]

function Sidebar({ me, onNavigate }) {
  const perms = new Set(me.permissions)
  return (
    <nav className="flex h-full flex-col gap-6 bg-ink-950 px-3 py-5" aria-label="Navigation de la console">
      <div className="flex items-center gap-2.5 px-2">
        <img src="/favicon.svg" alt="" className="size-8" />
        <span className="leading-tight">
          <span className="block text-sm font-bold tracking-tight text-white">Console ULB</span>
          <span className="block text-[11px] text-ink-300">Administration de la plateforme</span>
        </span>
      </div>
      <div className="rounded-lg bg-ink-800 px-3 py-2 ring-1 ring-ink-700">
        <p className="text-[11px] uppercase tracking-wider text-ink-400">Votre rôle</p>
        <p className="flex items-center gap-2 text-sm font-medium text-white">
          <ShieldCheck className="size-4 text-brand-400" aria-hidden /> {me.role_label}
        </p>
      </div>
      <div className="flex-1 space-y-1 overflow-y-auto">
        {NAV.filter((i) => perms.has(i.permission)).map(({ to, end, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors ${
                isActive ? 'bg-brand-500 font-medium text-ink-900' : 'text-ink-300 hover:bg-ink-800 hover:text-white'
              }`
            }
          >
            <Icon className="size-4" aria-hidden /> {label}
          </NavLink>
        ))}
      </div>
      <Link
        to="/dashboard"
        className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-ink-300 hover:bg-ink-800 hover:text-white"
      >
        <ArrowLeft className="size-4" aria-hidden /> Retour à mon espace
      </Link>
    </nav>
  )
}

function Shell({ me }) {
  const [mobileOpen, setMobileOpen] = useState(false)
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[260px_1fr]">
      <aside className="hidden lg:sticky lg:top-0 lg:block lg:h-screen">
        <Sidebar me={me} />
      </aside>
      {mobileOpen && (
        <div className="fixed inset-0 z-30 lg:hidden">
          <button type="button" className="absolute inset-0 bg-ink-950/60" onClick={() => setMobileOpen(false)} aria-label="Fermer le menu" />
          <aside className="relative h-full w-72">
            <Sidebar me={me} onNavigate={() => setMobileOpen(false)} />
          </aside>
        </div>
      )}
      <div className="min-w-0">
        <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b border-ink-100 bg-white/80 px-4 backdrop-blur lg:px-8 dark:border-ink-800 dark:bg-ink-950/80">
          <button type="button" className="rounded-lg p-2 lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Ouvrir le menu">
            <Menu className="size-5" />
          </button>
          <Badge tone="warning">Console d'administration ULB</Badge>
          <div className="flex-1" />
          <UserButton />
        </header>
        <main className="mx-auto max-w-6xl px-4 py-8 lg:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}

function Centered({ children }) {
  return <div className="mx-auto flex min-h-screen max-w-xl items-center justify-center px-4">{children}</div>
}

export default function PlatformLayout() {
  const api = useApi()
  const me = useQuery({ queryKey: ['platform', 'me'], queryFn: api.platformMe, retry: false })
  const value = useMemo(() => {
    const perms = new Set(me.data?.permissions ?? [])
    return { me: me.data, can: (p) => perms.has(p) }
  }, [me.data])

  if (me.isLoading) return <LoadingState label="Vérification de vos accès…" />
  if (me.error?.status === 404) {
    return (
      <Centered>
        <div className="text-center">
          <p className="text-5xl font-semibold text-ink-300">404</p>
          <p className="mt-2 text-ink-500">Cette page n'existe pas.</p>
          <Link to="/dashboard" className="mt-4 inline-block text-sm text-brand-600 hover:underline">Retour à l'accueil</Link>
        </div>
      </Centered>
    )
  }
  if (me.error) return <Centered><ErrorState error={me.error} onRetry={me.refetch} /></Centered>
  if (!me.data.mfa_verified) {
    return (
      <Centered>
        <MfaRequiredState description="La console d'administration ULB exige la double authentification. Activez-la sur votre compte puis confirmez-la : aucune donnée n'est accessible sans second facteur." />
      </Centered>
    )
  }

  return (
    <PlatformContext.Provider value={value}>
      <Shell me={me.data} />
    </PlatformContext.Provider>
  )
}
