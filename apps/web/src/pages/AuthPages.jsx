/**
 * Connexion / inscription : entièrement déléguées à Clerk (mot de passe, Google,
 * vérification email, réinitialisation, MFA). Aucun identifiant ne transite par notre code.
 */
import { SignIn, SignUp } from '@clerk/react'
import { useSearchParams } from 'react-router'

import { safeInternalPath } from '../components/layout/guards.jsx'

function AuthLayout({ children }) {
  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="relative hidden flex-col justify-between overflow-hidden bg-ink-900 p-12 text-white lg:flex">
        <div className="flex items-center gap-3">
          <img src="/favicon.svg" alt="" className="size-10" />
          <span className="text-lg font-semibold">ULB Business Suite</span>
        </div>
        <div className="relative z-10 max-w-md">
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            Un seul compte.
            <br />
            <span className="text-brand-500">Sept logiciels</span> pour piloter votre entreprise.
          </h1>
          <p className="mt-4 text-ink-300">
            Publicité, marketing, communication, CRM, facturation, comptabilité et productivité, connectés entre eux.
          </p>
        </div>
        <p className="text-xs text-ink-400">© {new Date().getFullYear()} ULB Agence</p>
        <div className="absolute -right-24 -bottom-24 size-96 rounded-full bg-brand-500/10 blur-3xl" aria-hidden />
      </section>
      <section className="flex items-center justify-center p-6">{children}</section>
    </div>
  )
}

function useRedirect() {
  const [params] = useSearchParams()
  return safeInternalPath(params.get('redirect'))
}

export function SignInPage() {
  const redirect = useRedirect()
  return (
    <AuthLayout>
      <SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" fallbackRedirectUrl={redirect} />
    </AuthLayout>
  )
}

export function SignUpPage() {
  const redirect = useRedirect()
  return (
    <AuthLayout>
      <SignUp routing="path" path="/sign-up" signInUrl="/sign-in" fallbackRedirectUrl={redirect} />
    </AuthLayout>
  )
}
