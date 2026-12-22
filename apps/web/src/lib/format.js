/** Formatage localisé (fr) des dates, montants et libellés. */

const dateFmt = new Intl.DateTimeFormat('fr-FR', { day: '2-digit', month: 'short', year: 'numeric' })
const dateTimeFmt = new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' })

export const formatDate = (value) => (value ? dateFmt.format(new Date(value)) : '—')
export const formatDateTime = (value) => (value ? dateTimeFmt.format(new Date(value)) : '—')

export function formatMoney(amount, currency = 'XOF') {
  const n = Number(amount)
  if (Number.isNaN(n)) return '—'
  return new Intl.NumberFormat('fr-FR', { style: 'currency', currency, maximumFractionDigits: 0 }).format(n)
}

const AUDIT_LABELS = {
  'organization.created': "a créé l'organisation",
  'organization.updated': "a modifié l'organisation",
  'organization.deactivated': "a désactivé l'organisation",
  'member.invited': 'a invité un membre',
  'member.role_changed': "a modifié le rôle d'un membre",
  'member.removed': 'a retiré un membre',
  'member.left': "a quitté l'organisation",
  'invitation.accepted': 'a rejoint l’organisation',
  'invitation.revoked': 'a révoqué une invitation',
  'invitation.resent': 'a renvoyé une invitation',
  'role.created': 'a créé un rôle',
  'role.updated': 'a modifié un rôle',
  'role.deleted': 'a supprimé un rôle',
  'module.activated': 'a activé un logiciel',
  'module.deactivated': 'a désactivé un logiciel',
  'subscription.changed': "a changé d'offre",
  'subscription.cancel_scheduled': 'a programmé la résiliation',
  // Console ULB
  'platform.staff.bootstrapped': 'a été désigné Propriétaire de la plateforme (serveur)',
  'platform.staff.granted': "a donné un accès à l'équipe ULB",
  'platform.staff.role_changed': "a modifié le rôle d'un membre de l'équipe ULB",
  'platform.staff.revoked': "a retiré un accès à l'équipe ULB",
  'platform.organization.suspended': 'a suspendu une organisation',
  'platform.organization.reactivated': 'a réactivé une organisation',
  'platform.subscription.assigned': 'a attribué une offre',
  'platform.user.deactivated': 'a désactivé un compte utilisateur',
  'platform.user.reactivated': 'a réactivé un compte utilisateur',
}
export const auditLabel = (action) => AUDIT_LABELS[action] ?? action

export const SUBSCRIPTION_STATUS = {
  active: { label: 'Actif', tone: 'success' },
  trialing: { label: "Période d'essai", tone: 'brand' },
  past_due: { label: 'Paiement en retard', tone: 'warning' },
  cancelled: { label: 'Résilié', tone: 'neutral' },
  expired: { label: 'Expiré', tone: 'danger' },
}
