/**
 * Acceptation d'une invitation.
 *
 * Le token arrive dans le FRAGMENT d'URL (#token=...) : il n'est jamais transmis aux
 * serveurs (ni logs, ni Referer). Il est immédiatement retiré de la barre d'adresse et
 * conservé en sessionStorage le temps d'une éventuelle connexion, puis effacé.
 */
import { useAuth } from '@clerk/react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MailCheck } from 'lucide-react'
import { useState } from 'react'
import { Navigate, useNavigate } from 'react-router'

import { Alert, Button, Card, ErrorState, LoadingState } from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { rememberActiveOrganization } from '../context/OrganizationContext.jsx'
import { formatDate } from '../lib/format.js'

const STORAGE_KEY = 'ulb.pendingInvitation'
const TOKEN_RE = /^[A-Za-z0-9_-]{20,128}$/

function captureToken() {
  const fromHash = new URLSearchParams(window.location.hash.slice(1)).get('token')
  if (fromHash && TOKEN_RE.test(fromHash)) {
    sessionStorage.setItem(STORAGE_KEY, fromHash)
    window.history.replaceState(null, '', window.location.pathname)
    return fromHash
  }
  const stored = sessionStorage.getItem(STORAGE_KEY)
  return stored && TOKEN_RE.test(stored) ? stored : null
}

function InvitationCard({ token }) {
  const api = useApi()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const preview = useQuery({ queryKey: ['invitation', 'preview'], queryFn: () => api.previewInvitation(token), retry: false })
  const accept = useMutation({
    mutationFn: () => api.acceptInvitation(token),
    onSuccess: async (membership) => {
      sessionStorage.removeItem(STORAGE_KEY)
      await queryClient.invalidateQueries({ queryKey: ['me', 'organizations'] })
      rememberActiveOrganization(membership.organization.id)
      navigate('/dashboard')
    },
  })

  if (preview.isLoading) return <LoadingState label="Vérification de l'invitation…" />
  if (preview.error) {
    sessionStorage.removeItem(STORAGE_KEY)
    return <ErrorState error={preview.error} />
  }
  const inv = preview.data
  return (
    <Card className="w-full max-w-md text-center">
      <span className="mx-auto flex size-14 items-center justify-center rounded-full bg-brand-100 text-brand-700">
        <MailCheck className="size-7" aria-hidden />
      </span>
      <h1 className="mt-4 text-xl font-semibold">Rejoindre {inv.organization_name}</h1>
      <p className="mt-2 text-sm text-ink-500">
        {inv.invited_by_name || 'Un administrateur'} vous invite en tant que <strong>{inv.role_name}</strong>.
      </p>
      <p className="mt-1 text-xs text-ink-400">
        Invitation destinée à {inv.invited_email} · valable jusqu'au {formatDate(inv.expires_at)}
      </p>
      {accept.error && <div className="mt-4 text-left"><Alert>{accept.error.userMessage}</Alert></div>}
      <Button className="mt-6 w-full" loading={accept.isPending} onClick={() => accept.mutate()}>
        Accepter l'invitation
      </Button>
    </Card>
  )
}

export default function AcceptInvitationPage() {
  const { isLoaded, isSignedIn } = useAuth()
  const [token] = useState(captureToken)

  if (!token) return <div className="flex min-h-screen items-center justify-center p-6"><ErrorState error={{ userMessage: 'Lien d’invitation invalide ou incomplet.' }} /></div>
  if (!isLoaded) return <LoadingState />
  if (!isSignedIn) return <Navigate to="/sign-up?redirect=/invitations/accept" replace />
  return (
    <div className="flex min-h-screen items-center justify-center p-6">
      <InvitationCard token={token} />
    </div>
  )
}
