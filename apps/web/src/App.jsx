/**
 * Racine de l'application : fournisseurs (Clerk, React Query, API, thème) et routes.
 *
 * Arbre de routes :
 *   /sign-in, /sign-up            publiques (Clerk)
 *   /invitations/accept           gère elle-même l'état connecté / non connecté
 *   RequireAuth
 *     /account/security           sécurité du compte (2FA), sans organisation requise
 *     /platform/*                 console d'administration ULB (équipe ULB + 2FA, vérifié par l'API)
 *     OrganizationProvider
 *       /organizations/new        accessible même sans organisation (onboarding)
 *       RequireOrganization > AppShell
 *         /dashboard, /team, /settings, /activity, /applications, /billing, ...
 *         /contacts, /contacts/:contactId                      (RelanceFX ou TeamBox actif)
 *         /apps/relancefx[/leads[/:id] | /followups | /settings]
 *         /apps/teambox[/:conversationId]
 */
import { ClerkProvider } from '@clerk/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { createBrowserRouter, Navigate, Outlet, RouterProvider, useNavigate } from 'react-router'

import { AppShell } from './components/layout/AppShell.jsx'
import { RequireAuth, RequireOrganization } from './components/layout/guards.jsx'
import { LoadingState } from './components/ui/index.jsx'
import { ApiProvider } from './context/ApiContext.jsx'
import { OrganizationProvider } from './context/OrganizationContext.jsx'
import { ThemeProvider } from './context/ThemeContext.jsx'
import { ApiError } from './lib/api/errors.js'
import { config } from './lib/config.js'
import { SignInPage, SignUpPage } from './pages/AuthPages.jsx'

// Découpage du code : chaque page n'est téléchargée qu'à la première visite.
const DashboardPage = lazy(() => import('./pages/DashboardPage.jsx'))
const TeamPage = lazy(() => import('./pages/TeamPage.jsx'))
const SettingsPage = lazy(() => import('./pages/SettingsPage.jsx'))
const BillingPage = lazy(() => import('./pages/BillingPage.jsx'))
const ApplicationsPage = lazy(() => import('./pages/ApplicationsPage.jsx'))
const ApplicationDetailPage = lazy(() => import('./pages/ApplicationsPage.jsx').then((m) => ({ default: m.ApplicationDetailPage })))
const AcceptInvitationPage = lazy(() => import('./pages/AcceptInvitationPage.jsx'))
const NewOrganizationPage = lazy(() => import('./pages/OrganizationPages.jsx').then((m) => ({ default: m.NewOrganizationPage })))
const OrganizationsPage = lazy(() => import('./pages/OrganizationPages.jsx').then((m) => ({ default: m.OrganizationsPage })))
const misc = (name) => lazy(() => import('./pages/MiscPages.jsx').then((m) => ({ default: m[name] })))
const NotificationsPage = misc('NotificationsPage')
const ActivityPage = misc('ActivityPage')
const IntegrationsPage = misc('IntegrationsPage')
const NotFoundPage = misc('NotFoundPage')
const crm = (file, name) => lazy(() => import(`./pages/crm/${file}.jsx`).then((m) => ({ default: m[name] })))
const ContactsPage = crm('ContactsPages', 'ContactsPage')
const ContactDetailPage = crm('ContactsPages', 'ContactDetailPage')
const RelanceFXLayout = crm('RelanceFXPages', 'RelanceFXLayout')
const PipelinePage = crm('RelanceFXPages', 'PipelinePage')
const LeadsPage = crm('RelanceFXPages', 'LeadsPage')
const LeadDetailPage = crm('RelanceFXPages', 'LeadDetailPage')
const FollowUpsPage = crm('RelanceFXPages', 'FollowUpsPage')
const PipelineSettingsPage = crm('RelanceFXPages', 'PipelineSettingsPage')
const TeamBoxPage = crm('TeamBoxPage', 'default')
const AccountSecurityPage = lazy(() => import('./pages/AccountSecurityPage.jsx'))
const StandaloneLayout = lazy(() => import('./pages/AccountSecurityPage.jsx').then((m) => ({ default: m.StandaloneLayout })))
const PlatformLayout = lazy(() => import('./pages/platform/PlatformLayout.jsx'))
const platform = (name) => lazy(() => import('./pages/platform/PlatformPages.jsx').then((m) => ({ default: m[name] })))
const PlatformOverviewPage = platform('PlatformOverviewPage')
const PlatformOrganizationsPage = platform('PlatformOrganizationsPage')
const PlatformOrganizationDetailPage = platform('PlatformOrganizationDetailPage')
const PlatformUsersPage = platform('PlatformUsersPage')
const PlatformUserDetailPage = platform('PlatformUserDetailPage')
const PlatformTeamPage = platform('PlatformTeamPage')
const PlatformAuditPage = platform('PlatformAuditPage')

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Inutile de réessayer une erreur client (4xx) : seules les pannes réseau/serveur le méritent.
      retry: (count, error) => count < 2 && (!(error instanceof ApiError) || error.status === 0 || error.status >= 500),
    },
    mutations: { retry: false },
  },
})

/** Fournisseurs qui dépendent du routeur (navigation Clerk intégrée à React Router). */
function RootProviders() {
  const navigate = useNavigate()
  return (
    <ClerkProvider
      publishableKey={config.clerkPublishableKey}
      routerPush={(to) => navigate(to)}
      routerReplace={(to) => navigate(to, { replace: true })}
      afterSignOutUrl="/sign-in"
      signInUrl="/sign-in"
      signUpUrl="/sign-up"
    >
      <ApiProvider>
        <Suspense fallback={<LoadingState />}>
          <Outlet />
        </Suspense>
      </ApiProvider>
    </ClerkProvider>
  )
}

function OrganizationLayout() {
  return (
    <OrganizationProvider>
      <Outlet />
    </OrganizationProvider>
  )
}

function OnboardingLayout() {
  return (
    <div className="min-h-screen px-4 py-12">
      <Outlet />
    </div>
  )
}

const router = createBrowserRouter([
  {
    element: <RootProviders />,
    children: [
      { path: '/sign-in/*', element: <SignInPage /> },
      { path: '/sign-up/*', element: <SignUpPage /> },
      { path: '/invitations/accept', element: <AcceptInvitationPage /> },
      {
        element: <RequireAuth />,
        children: [
          { element: <StandaloneLayout />, children: [{ path: '/account/security', element: <AccountSecurityPage /> }] },
          {
            path: '/platform',
            element: <PlatformLayout />,
            children: [
              { index: true, element: <PlatformOverviewPage /> },
              { path: 'organizations', element: <PlatformOrganizationsPage /> },
              { path: 'organizations/:organizationId', element: <PlatformOrganizationDetailPage /> },
              { path: 'users', element: <PlatformUsersPage /> },
              { path: 'users/:userId', element: <PlatformUserDetailPage /> },
              { path: 'team', element: <PlatformTeamPage /> },
              { path: 'audit', element: <PlatformAuditPage /> },
              { path: '*', element: <NotFoundPage /> },
            ],
          },
          {
            element: <OrganizationLayout />,
            children: [
              { element: <OnboardingLayout />, children: [{ path: '/organizations/new', element: <NewOrganizationPage /> }] },
              {
                element: <RequireOrganization />,
                children: [
                  {
                    element: <AppShell />,
                    children: [
                      { path: '/', element: <Navigate to="/dashboard" replace /> },
                      { path: '/dashboard', element: <DashboardPage /> },
                      { path: '/organizations', element: <OrganizationsPage /> },
                      { path: '/team', element: <TeamPage /> },
                      { path: '/settings', element: <SettingsPage /> },
                      { path: '/activity', element: <ActivityPage /> },
                      { path: '/applications', element: <ApplicationsPage /> },
                      { path: '/applications/:module', element: <ApplicationDetailPage /> },
                      { path: '/billing', element: <BillingPage /> },
                      { path: '/notifications', element: <NotificationsPage /> },
                      { path: '/integrations', element: <IntegrationsPage /> },
                      { path: '/contacts', element: <ContactsPage /> },
                      { path: '/contacts/:contactId', element: <ContactDetailPage /> },
                      {
                        path: '/apps/relancefx',
                        element: <RelanceFXLayout />,
                        children: [
                          { index: true, element: <PipelinePage /> },
                          { path: 'leads', element: <LeadsPage /> },
                          { path: 'leads/:leadId', element: <LeadDetailPage /> },
                          { path: 'followups', element: <FollowUpsPage /> },
                          { path: 'settings', element: <PipelineSettingsPage /> },
                        ],
                      },
                      { path: '/apps/teambox', element: <TeamBoxPage /> },
                      { path: '/apps/teambox/:conversationId', element: <TeamBoxPage /> },
                      { path: '*', element: <NotFoundPage /> },
                    ],
                  },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
])

function ConfigError() {
  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <div className="max-w-lg rounded-xl bg-white p-6 ring-1 ring-red-200">
        <h1 className="text-lg font-semibold text-red-600">Configuration invalide</h1>
        <ul className="mt-3 list-disc space-y-1 pl-5 text-sm text-ink-600">
          {config.errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
        <p className="mt-4 text-sm text-ink-500">Renseignez apps/web/.env.local (voir .env.example) puis relancez.</p>
      </div>
    </div>
  )
}

export default function App() {
  if (config.errors.length) return <ConfigError />
  return (
    <ThemeProvider>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ThemeProvider>
  )
}
