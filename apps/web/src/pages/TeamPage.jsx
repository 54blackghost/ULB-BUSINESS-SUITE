import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { MailPlus, RotateCw, Trash2, UserMinus } from 'lucide-react'
import { useState } from 'react'

import { Can, RequirePermission } from '../components/layout/guards.jsx'
import {
  Alert,
  Avatar,
  Badge,
  Button,
  Card,
  DataTable,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Select,
} from '../components/ui/index.jsx'
import { useApi } from '../context/ApiContext.jsx'
import { useOrganization } from '../context/OrganizationContext.jsx'
import { ApiError } from '../lib/api/errors.js'
import { formatDate } from '../lib/format.js'

function InviteModal({ open, onClose, roles }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const queryClient = useQueryClient()
  const [email, setEmail] = useState('')
  const [roleId, setRoleId] = useState('')
  const options = roles.filter((r) => r.slug !== 'owner').map((r) => ({ value: r.id, label: r.name }))
  const selectedRole = roleId || options.at(-1)?.value || ''

  const mutation = useMutation({
    mutationFn: () => api.invite(orgId, { email, role_id: selectedRole }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['org', orgId] })
      setEmail('')
      onClose()
    },
  })
  const fieldErrors = mutation.error instanceof ApiError ? mutation.error.fieldErrors : {}

  return (
    <Modal
      open={open}
      onClose={onClose}
      title="Inviter un collaborateur"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Annuler</Button>
          <Button form="invite-form" type="submit" loading={mutation.isPending} icon={MailPlus}>Envoyer l'invitation</Button>
        </>
      }
    >
      <form
        id="invite-form"
        className="space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          mutation.mutate()
        }}
      >
        <Input label="Adresse email" type="email" required maxLength={254} value={email} onChange={(e) => setEmail(e.target.value)} error={fieldErrors.email} autoFocus />
        <Select label="Rôle" options={options} value={selectedRole} onChange={(e) => setRoleId(e.target.value)} error={fieldErrors.role_id} />
        <p className="text-xs text-ink-400">
          L'invitation expire après 7 jours. Elle ne pourra être acceptée que par un compte vérifié utilisant cette adresse.
        </p>
        {mutation.error && !Object.keys(fieldErrors).length && <Alert>{mutation.error.userMessage}</Alert>}
      </form>
    </Modal>
  )
}

function MembersTable({ roles }) {
  const api = useApi()
  const { orgId, active, can } = useOrganization()
  const queryClient = useQueryClient()
  const members = useQuery({ queryKey: ['org', orgId, 'members'], queryFn: () => api.members(orgId) })
  const [actionError, setActionError] = useState(null)

  const onError = (err) => setActionError(err)
  const onSuccess = () => {
    setActionError(null)
    queryClient.invalidateQueries({ queryKey: ['org', orgId] })
  }
  const changeRole = useMutation({ mutationFn: ({ id, roleId }) => api.changeMemberRole(orgId, id, roleId), onSuccess, onError })
  const remove = useMutation({ mutationFn: (id) => api.removeMember(orgId, id), onSuccess, onError })

  if (members.isLoading) return <LoadingState />
  if (members.error) return <ErrorState error={members.error} onRetry={members.refetch} />

  const roleOptions = roles.map((r) => ({ value: r.id, label: r.name }))
  const columns = [
    {
      key: 'user',
      header: 'Membre',
      render: (m) => (
        <div className="flex items-center gap-3">
          <Avatar name={m.user.full_name || m.user.email} src={m.user.avatar_url} size="sm" />
          <div>
            <p className="font-medium">
              {m.user.full_name || '—'} {m.id === active.membership_id && <span className="text-xs text-ink-400">(vous)</span>}
            </p>
            <p className="text-xs text-ink-400">{m.user.email}</p>
          </div>
        </div>
      ),
    },
    {
      key: 'role',
      header: 'Rôle',
      render: (m) =>
        can('members.update') && roles.length > 0 && m.id !== active.membership_id ? (
          <select
            aria-label={`Rôle de ${m.user.email}`}
            className="rounded-md bg-transparent py-1 text-sm ring-1 ring-ink-200 dark:ring-ink-700"
            value={m.role.id}
            disabled={changeRole.isPending}
            onChange={(e) => changeRole.mutate({ id: m.id, roleId: e.target.value })}
          >
            {roleOptions.map((o) => (
              <option key={o.value} value={o.value}>{o.label}</option>
            ))}
          </select>
        ) : (
          <Badge tone={m.role.slug === 'owner' ? 'brand' : 'neutral'}>{m.role.name}</Badge>
        ),
    },
    { key: 'joined_at', header: 'Depuis', render: (m) => formatDate(m.joined_at) },
    {
      key: 'actions',
      header: '',
      className: 'text-right',
      render: (m) =>
        m.id === active.membership_id ? null : (
          <Can permission="members.remove">
            <Button
              size="sm"
              variant="ghost"
              icon={UserMinus}
              aria-label={`Retirer ${m.user.email}`}
              onClick={() => window.confirm(`Retirer ${m.user.email} de l'organisation ?`) && remove.mutate(m.id)}
            />
          </Can>
        ),
    },
  ]

  return (
    <>
      {actionError && <div className="mb-4"><Alert>{actionError.userMessage}</Alert></div>}
      <DataTable columns={columns} rows={members.data.results} />
    </>
  )
}

function PendingInvitations() {
  const api = useApi()
  const { orgId } = useOrganization()
  const queryClient = useQueryClient()
  const invitations = useQuery({ queryKey: ['org', orgId, 'invitations'], queryFn: () => api.invitations(orgId) })
  const onSuccess = () => queryClient.invalidateQueries({ queryKey: ['org', orgId] })
  const resend = useMutation({ mutationFn: (id) => api.resendInvitation(orgId, id), onSuccess })
  const revoke = useMutation({ mutationFn: (id) => api.revokeInvitation(orgId, id), onSuccess })

  const rows = invitations.data?.results ?? []
  if (!rows.length) return null
  return (
    <Card className="mt-6">
      <h2 className="mb-3 font-semibold">Invitations en attente</h2>
      {(resend.error || revoke.error) && <div className="mb-3"><Alert>{(resend.error || revoke.error).userMessage}</Alert></div>}
      <DataTable
        rows={rows}
        columns={[
          { key: 'email', header: 'Email' },
          { key: 'role', header: 'Rôle', render: (i) => <Badge>{i.role.name}</Badge> },
          { key: 'expires_at', header: 'Expire le', render: (i) => formatDate(i.expires_at) },
          {
            key: 'actions',
            header: '',
            className: 'text-right',
            render: (i) => (
              <Can permission="members.invite">
                <div className="flex justify-end gap-1">
                  <Button size="sm" variant="ghost" icon={RotateCw} loading={resend.isPending && resend.variables === i.id} onClick={() => resend.mutate(i.id)}>
                    Renvoyer
                  </Button>
                  <Button size="sm" variant="ghost" icon={Trash2} onClick={() => revoke.mutate(i.id)} aria-label={`Révoquer ${i.email}`} />
                </div>
              </Can>
            ),
          },
        ]}
      />
    </Card>
  )
}

function TeamContent() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const [inviteOpen, setInviteOpen] = useState(false)
  const roles = useQuery({
    queryKey: ['org', orgId, 'roles'],
    queryFn: () => api.roles(orgId),
    enabled: can('roles.view'),
  })
  const roleList = roles.data ?? []

  return (
    <>
      <PageHeader
        title="Équipe"
        description="Gérez les collaborateurs de votre organisation et leurs droits d'accès."
        actions={
          <Can permission="members.invite">
            <Button icon={MailPlus} onClick={() => setInviteOpen(true)} disabled={!roleList.length}>Inviter</Button>
          </Can>
        }
      />
      <Card>{roles.isLoading ? <LoadingState /> : <MembersTable roles={roleList} />}</Card>
      <PendingInvitations />
      {roleList.length > 0 && <InviteModal open={inviteOpen} onClose={() => setInviteOpen(false)} roles={roleList} />}
    </>
  )
}

export default function TeamPage() {
  return (
    <RequirePermission permission="members.view">
      <TeamContent />
    </RequirePermission>
  )
}
