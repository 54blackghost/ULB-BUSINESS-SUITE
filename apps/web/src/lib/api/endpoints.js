/**
 * Catalogue des appels à l'API ULB Core (un seul endroit à maintenir).
 * Chaque identifiant inséré dans un chemin est validé : pas d'injection de chemin.
 */

const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i
const SLUG_RE = /^[a-z0-9-]{1,50}$/

export function assertUuid(value) {
  if (!UUID_RE.test(String(value))) throw new Error('Identifiant invalide')
  return value
}

function slug(value) {
  if (!SLUG_RE.test(String(value))) throw new Error('Code invalide')
  return value
}

const org = (orgId, suffix = '') => `/organizations/${assertUuid(orgId)}/${suffix}`
const rfx = (orgId, suffix) => org(orgId, `relancefx/${suffix}`)
const tb = (orgId, suffix) => org(orgId, `teambox/${suffix}`)
const pf = (suffix = '') => `/platform/${suffix}`

export function buildEndpoints(api) {
  return {
    // Identité
    me: () => api.get('/me/'),
    updateMe: (data) => api.patch('/me/', data),
    myOrganizations: () => api.get('/me/organizations/'),
    confirmMfa: () => api.post('/me/mfa/confirm/', undefined, { freshToken: true }),

    // Organisations
    createOrganization: (data) => api.post('/organizations/', data),
    organization: (orgId) => api.get(org(orgId)),
    updateOrganization: (orgId, data) => api.patch(org(orgId), data),
    deactivateOrganization: (orgId, confirmSlug) => api.delete(org(orgId), { confirm_slug: confirmSlug }),
    dashboard: (orgId) => api.get(org(orgId, 'dashboard/')),

    // Membres & invitations
    members: (orgId, page = 1) => api.get(org(orgId, 'members/'), { query: { page } }),
    invite: (orgId, data) => api.post(org(orgId, 'members/invite/'), data),
    changeMemberRole: (orgId, memberId, roleId) =>
      api.patch(org(orgId, `members/${assertUuid(memberId)}/`), { role_id: roleId }),
    removeMember: (orgId, memberId) => api.delete(org(orgId, `members/${assertUuid(memberId)}/`)),
    invitations: (orgId) => api.get(org(orgId, 'invitations/')),
    resendInvitation: (orgId, id) => api.post(org(orgId, `invitations/${assertUuid(id)}/resend/`)),
    revokeInvitation: (orgId, id) => api.post(org(orgId, `invitations/${assertUuid(id)}/revoke/`)),
    previewInvitation: (token) => api.post('/invitations/preview/', { token }),
    acceptInvitation: (token) => api.post('/invitations/accept/', { token }),

    // Rôles
    roles: (orgId) => api.get(org(orgId, 'roles/')),
    permissions: () => api.get('/permissions/'),

    // Logiciels
    orgModules: (orgId) => api.get(org(orgId, 'modules/')),
    activateModule: (orgId, code) => api.post(org(orgId, `modules/${slug(code)}/activate/`)),
    deactivateModule: (orgId, code) => api.post(org(orgId, `modules/${slug(code)}/deactivate/`)),

    // Abonnement
    plans: () => api.get('/plans/'),
    subscription: (orgId) => api.get(org(orgId, 'subscription/')),
    checkout: (orgId, planCode) => api.post(org(orgId, 'subscription/checkout/'), { plan_code: slug(planCode) }),
    cancelSubscription: (orgId) => api.post(org(orgId, 'subscription/cancel/')),
    invoices: (orgId) => api.get(org(orgId, 'subscription/invoices/')),

    // Notifications & audit
    notifications: (page = 1) => api.get('/notifications/', { query: { page } }),
    readNotification: (id) => api.patch(`/notifications/${assertUuid(id)}/read/`),
    readAllNotifications: () => api.post('/notifications/read-all/'),
    auditLogs: (orgId, page = 1) => api.get(org(orgId, 'audit-logs/'), { query: { page } }),

    // Contacts (référentiel partagé RelanceFX / TeamBox)
    contacts: (orgId, query = {}) => api.get(org(orgId, 'contacts/'), { query }),
    contact: (orgId, id) => api.get(org(orgId, `contacts/${assertUuid(id)}/`)),
    createContact: (orgId, data, { allowDuplicate = false } = {}) =>
      api.post(org(orgId, 'contacts/'), data, { query: allowDuplicate ? { allow_duplicate: 'true' } : undefined }),
    updateContact: (orgId, id, data) => api.patch(org(orgId, `contacts/${assertUuid(id)}/`), data),
    archiveContact: (orgId, id) => api.delete(org(orgId, `contacts/${assertUuid(id)}/`)),

    // RelanceFX (CRM)
    rfxPipeline: (orgId) => api.get(rfx(orgId, 'pipeline/')),
    rfxStats: (orgId) => api.get(rfx(orgId, 'stats/')),
    rfxMembers: (orgId) => api.get(rfx(orgId, 'members/')),
    rfxStages: (orgId) => api.get(rfx(orgId, 'stages/')),
    rfxCreateStage: (orgId, data) => api.post(rfx(orgId, 'stages/'), data),
    rfxUpdateStage: (orgId, id, data) => api.patch(rfx(orgId, `stages/${assertUuid(id)}/`), data),
    rfxDeleteStage: (orgId, id) => api.delete(rfx(orgId, `stages/${assertUuid(id)}/`)),
    rfxReorderStages: (orgId, stageIds) => api.post(rfx(orgId, 'stages/reorder/'), { stage_ids: stageIds.map(assertUuid) }),
    rfxLeads: (orgId, query = {}) => api.get(rfx(orgId, 'leads/'), { query }),
    rfxLead: (orgId, id) => api.get(rfx(orgId, `leads/${assertUuid(id)}/`)),
    rfxCreateLead: (orgId, data) => api.post(rfx(orgId, 'leads/'), data),
    rfxUpdateLead: (orgId, id, data) => api.patch(rfx(orgId, `leads/${assertUuid(id)}/`), data),
    rfxDeleteLead: (orgId, id) => api.delete(rfx(orgId, `leads/${assertUuid(id)}/`)),
    rfxMoveLead: (orgId, id, stageId, lostReason = '') =>
      api.post(rfx(orgId, `leads/${assertUuid(id)}/move/`), { stage_id: assertUuid(stageId), lost_reason: lostReason }),
    rfxActivities: (orgId, id) => api.get(rfx(orgId, `leads/${assertUuid(id)}/activities/`)),
    rfxAddNote: (orgId, id, body) => api.post(rfx(orgId, `leads/${assertUuid(id)}/activities/`), { body }),
    rfxLeadFollowUps: (orgId, id) => api.get(rfx(orgId, `leads/${assertUuid(id)}/followups/`)),
    rfxCreateFollowUp: (orgId, leadId, data) => api.post(rfx(orgId, `leads/${assertUuid(leadId)}/followups/`), data),
    rfxFollowUps: (orgId, query = {}) => api.get(rfx(orgId, 'followups/'), { query }),
    rfxUpdateFollowUp: (orgId, id, data) => api.patch(rfx(orgId, `followups/${assertUuid(id)}/`), data),
    rfxDeleteFollowUp: (orgId, id) => api.delete(rfx(orgId, `followups/${assertUuid(id)}/`)),
    rfxCompleteFollowUp: (orgId, id, notes = '') => api.post(rfx(orgId, `followups/${assertUuid(id)}/complete/`), { notes }),

    // TeamBox (boîte de réception partagée)
    tbStats: (orgId) => api.get(tb(orgId, 'stats/')),
    tbAgents: (orgId) => api.get(tb(orgId, 'agents/')),
    tbConversations: (orgId, query = {}) => api.get(tb(orgId, 'conversations/'), { query }),
    tbConversation: (orgId, id) => api.get(tb(orgId, `conversations/${assertUuid(id)}/`)),
    tbCreateConversation: (orgId, data) => api.post(tb(orgId, 'conversations/'), data),
    tbUpdateConversation: (orgId, id, data) => api.patch(tb(orgId, `conversations/${assertUuid(id)}/`), data),
    tbAssign: (orgId, id, userId) =>
      api.post(tb(orgId, `conversations/${assertUuid(id)}/assign/`), { user_id: userId ? assertUuid(userId) : null }),
    tbMessages: (orgId, id) => api.get(tb(orgId, `conversations/${assertUuid(id)}/messages/`)),
    tbPostMessage: (orgId, id, data) => api.post(tb(orgId, `conversations/${assertUuid(id)}/messages/`), data),

    // Console d'administration ULB (équipe ULB uniquement, 2FA obligatoire côté serveur)
    platformMe: () => api.get(pf('me/')),
    platformOverview: () => api.get(pf('overview/')),
    platformOrganizations: (query = {}) => api.get(pf('organizations/'), { query }),
    platformOrganization: (id) => api.get(pf(`organizations/${assertUuid(id)}/`)),
    platformSuspendOrganization: (id, reason) => api.post(pf(`organizations/${assertUuid(id)}/suspend/`), { reason }),
    platformReactivateOrganization: (id, reason) =>
      api.post(pf(`organizations/${assertUuid(id)}/reactivate/`), { reason }),
    platformAssignPlan: (id, data) => api.post(pf(`organizations/${assertUuid(id)}/subscription/`), data),
    platformPlans: () => api.get(pf('plans/')),
    platformUsers: (query = {}) => api.get(pf('users/'), { query }),
    platformUser: (id) => api.get(pf(`users/${assertUuid(id)}/`)),
    platformDeactivateUser: (id, reason) => api.post(pf(`users/${assertUuid(id)}/deactivate/`), { reason }),
    platformReactivateUser: (id, reason) => api.post(pf(`users/${assertUuid(id)}/reactivate/`), { reason }),
    platformStaff: () => api.get(pf('staff/')),
    platformGrantStaff: (data) => api.post(pf('staff/'), data),
    platformChangeStaffRole: (id, role) => api.patch(pf(`staff/${assertUuid(id)}/`), { role }),
    platformRevokeStaff: (id) => api.delete(pf(`staff/${assertUuid(id)}/`)),
    platformAuditLogs: (query = {}) => api.get(pf('audit-logs/'), { query }),
  }
}
