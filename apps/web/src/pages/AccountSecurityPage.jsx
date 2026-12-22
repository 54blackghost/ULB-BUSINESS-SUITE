/**
 * Sécurité du compte : activation de la double authentification (2FA).
 *
 * L'enrôlement (application d'authentification, codes de secours) est entièrement
 * géré par le composant Clerk <UserProfile> : aucun secret TOTP ni code ne passe
 * par notre code. Nous affichons seulement l'état et proposons de « confirmer »
 * la 2FA pour la session en cours (une session ouverte AVANT l'activation ne porte
 * pas encore de preuve de second facteur côté serveur).
 *
 * Page accessible sans organisation : un employé ULB ou un nouvel invité doit
 * pouvoir sécuriser son compte avant tout.
 */
import { UserButton, UserProfile, useUser } from '@clerk/react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CheckCircle2, ShieldAlert, ShieldCheck } from 'lucide-react'
import { Link, Outlet, useNavigate } from 'react-router'

import { Alert, Badge, Button, Card, PageHeader } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useMe } from '../lib/hooks.js'
import { useStepUp } from '../lib/stepUp.js'

/** Mise en page minimale (hors espace d'organisation). */
export function StandaloneLayout() {
  const navigate = useNavigate()
  return (
    <div className="min-h-screen">
      <header className="flex h-16 items-center gap-3 border-b border-ink-100 bg-white px-4 lg:px-8 dark:border-ink-800 dark:bg-ink-950">
        <button
          type="button"
          onClick={() => (window.history.length > 1 ? navigate(-1) : navigate('/dashboard'))}
          className="flex items-center gap-2 rounded-lg px-2 py-1 text-sm text-ink-500 hover:bg-ink-100 dark:hover:bg-ink-800"
        >
          <ArrowLeft className="size-4" aria-hidden /> Retour
        </button>
        <Link to="/dashboard" className="flex items-center gap-2">
          <img src="/favicon.svg" alt="" className="size-7" />
          <span className="text-sm font-semibold">ULB Business Suite</span>
        </Link>
        <div className="flex-1" />
        <UserButton />
      </header>
      <main className="mx-auto max-w-5xl px-4 py-8 lg:px-8">
        <Outlet />
      </main>
    </div>
  )
}

function MfaStatus() {
  const api = useApi()
  const queryClient = useQueryClient()
  const { user } = useUser()
  const me = useMe()
  const stepUp = useStepUp()
  const enrolled = user?.twoFactorEnabled === true
  const sessionVerified = me.data?.session_mfa_verified === true

  const confirm = useMutation({
    mutationFn: () => stepUp(() => api.confirmMfa()),
    onSuccess: () => {
      // Les écrans précédemment bloqués (organisation, console ULB) se rechargent avec la nouvelle preuve.
      queryClient.invalidateQueries({ queryKey: ['me'] })
      queryClient.invalidateQueries({ queryKey: ['platform'] })
      queryClient.invalidateQueries({ queryKey: ['org'] })
    },
  })

  return (
    <Card className="mb-6">
      <div className="flex flex-wrap items-start gap-4">
        <span
          className={`rounded-full p-3 ${enrolled ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' : 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300'}`}
        >
          {enrolled ? <ShieldCheck className="size-6" aria-hidden /> : <ShieldAlert className="size-6" aria-hidden />}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">Double authentification (2FA)</h2>
            <Badge tone={enrolled ? 'success' : 'warning'}>{enrolled ? 'Activée' : 'Non activée'}</Badge>
            {enrolled && (
              <Badge tone={sessionVerified ? 'success' : 'neutral'}>
                {sessionVerified ? 'Confirmée pour cette session' : 'À confirmer pour cette session'}
              </Badge>
            )}
          </div>
          {!enrolled ? (
            <>
            <ol className="mt-2 list-decimal space-y-1 pl-5 text-sm text-ink-600 dark:text-ink-300">
              <li>Installez une application d'authentification (Google Authenticator, Microsoft Authenticator, Authy…).</li>
              <li>
                Ci-dessous, ouvrez <strong>Sécurité</strong> puis <strong>Vérification en deux étapes</strong> et ajoutez
                l'application en scannant le QR code.
              </li>
              <li>Conservez précieusement vos codes de secours : ils vous dépannent si vous perdez votre téléphone.</li>
              <li>Revenez en haut de cette page et confirmez la 2FA pour votre session.</li>
            </ol>
            <p className="mt-2 text-xs text-ink-400">
              Vous ne voyez pas « Vérification en deux étapes » ? La double authentification n'est pas encore activée sur la
              plateforme : contactez le support ULB (administrateurs : Dashboard Clerk › User &amp; authentication ›
              Multi-factor).
            </p>
            </>
          ) : (
            <p className="mt-1 text-sm text-ink-500 dark:text-ink-400">
              Votre compte est protégé : un code de votre application est demandé à chaque connexion et avant les actions
              sensibles.
            </p>
          )}
          {enrolled && !sessionVerified && (
            <Button className="mt-4" icon={CheckCircle2} loading={confirm.isPending} onClick={() => confirm.mutate()}>
              Confirmer avec mon code 2FA
            </Button>
          )}
          {confirm.isSuccess && <div className="mt-3"><Alert tone="success">2FA confirmée pour cette session.</Alert></div>}
          {confirm.error && <div className="mt-3"><Alert>{confirm.error.userMessage}</Alert></div>}
        </div>
      </div>
    </Card>
  )
}

export default function AccountSecurityPage() {
  return (
    <>
      <PageHeader title="Sécurité du compte" description="Mot de passe, appareils connectés et double authentification." />
      <MfaStatus />
      <div className="flex justify-center">
        <UserProfile routing="hash" />
      </div>
    </>
  )
}
