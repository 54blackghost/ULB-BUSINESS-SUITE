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
const bfx = (orgId, suffix) => org(orgId, `billfx/${suffix}`)
const bfxDoc = (orgId, id, suffix = '') => bfx(orgId, `documents/${assertUuid(id)}/${suffix}`)
/** Actions simples autorisées sur un document (liste blanche : pas de chemin arbitraire). */
const cfx = (orgId, suffix) => org(orgId, `countfx/${suffix}`)
const stx = (orgId, suffix) => org(orgId, `screentimefx/${suffix}`)
const stxProject = (orgId, id, suffix = '') => stx(orgId, `projects/${assertUuid(id)}/${suffix}`)
const stxTask = (orgId, id, suffix = '') => stx(orgId, `tasks/${assertUuid(id)}/${suffix}`)
const cfxEntry = (orgId, id, suffix = '') => cfx(orgId, `entries/${assertUuid(id)}/${suffix}`)

const DOCUMENT_ACTIONS = new Set(['send', 'accept', 'decline', 'convert', 'duplicate', 'issue'])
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

    // BillFX (facturation)
    bfxStats: (orgId) => api.get(bfx(orgId, 'stats/')),
    bfxMembers: (orgId) => api.get(bfx(orgId, 'members/')),
    bfxSettings: (orgId) => api.get(bfx(orgId, 'settings/')),
    bfxUpdateSettings: (orgId, data) => api.patch(bfx(orgId, 'settings/'), data),
    bfxProducts: (orgId, query = {}) => api.get(bfx(orgId, 'products/'), { query }),
    bfxCreateProduct: (orgId, data) => api.post(bfx(orgId, 'products/'), data),
    bfxUpdateProduct: (orgId, id, data) => api.patch(bfx(orgId, `products/${assertUuid(id)}/`), data),
    bfxDocuments: (orgId, query = {}) => api.get(bfx(orgId, 'documents/'), { query }),
    bfxDocument: (orgId, id) => api.get(bfxDoc(orgId, id)),
    bfxCreateDocument: (orgId, data) => api.post(bfx(orgId, 'documents/'), data),
    bfxUpdateDocument: (orgId, id, data) => api.patch(bfxDoc(orgId, id), data),
    bfxDeleteDocument: (orgId, id) => api.delete(bfxDoc(orgId, id)),
    bfxDocumentAction: (orgId, id, action) => {
      if (!DOCUMENT_ACTIONS.has(action)) throw new Error('Action invalide')
      return api.post(bfxDoc(orgId, id, `${action}/`))
    },
    bfxIssue: (orgId, id) => api.post(bfxDoc(orgId, id, 'issue/')),
    bfxCancel: (orgId, id, reason) => api.post(bfxDoc(orgId, id, 'cancel/'), { reason }),
    bfxDocumentPayments: (orgId, id) => api.get(bfxDoc(orgId, id, 'payments/')),
    bfxRecordPayment: (orgId, id, data) => api.post(bfxDoc(orgId, id, 'payments/'), data),
    bfxPayments: (orgId, query = {}) => api.get(bfx(orgId, 'payments/'), { query }),
    bfxVoidPayment: (orgId, id, reason) => api.post(bfx(orgId, `payments/${assertUuid(id)}/void/`), { reason }),

    // CountFX (comptabilité)
    cfxDashboard: (orgId) => api.get(cfx(orgId, 'dashboard/')),
    cfxSettings: (orgId) => api.get(cfx(orgId, 'settings/')),
    cfxUpdateSettings: (orgId, data) => api.patch(cfx(orgId, 'settings/'), data),
    cfxJournals: (orgId) => api.get(cfx(orgId, 'journals/')),
    cfxAccounts: (orgId, query = {}) => api.get(cfx(orgId, 'accounts/'), { query }),
    cfxCreateAccount: (orgId, data) => api.post(cfx(orgId, 'accounts/'), data),
    cfxUpdateAccount: (orgId, id, data) => api.patch(cfx(orgId, `accounts/${assertUuid(id)}/`), data),
    cfxLedger: (orgId, accountId, query = {}) => api.get(cfx(orgId, `accounts/${assertUuid(accountId)}/ledger/`), { query }),
    cfxEntries: (orgId, query = {}) => api.get(cfx(orgId, 'entries/'), { query }),
    cfxEntry: (orgId, id) => api.get(cfxEntry(orgId, id)),
    cfxCreateEntry: (orgId, data) => api.post(cfx(orgId, 'entries/'), data),
    cfxUpdateEntry: (orgId, id, data) => api.patch(cfxEntry(orgId, id), data),
    cfxDeleteEntry: (orgId, id) => api.delete(cfxEntry(orgId, id)),
    cfxPostEntry: (orgId, id) => api.post(cfxEntry(orgId, id, 'post/')),
    cfxReverseEntry: (orgId, id, date) => api.post(cfxEntry(orgId, id, 'reverse/'), { date }),
    cfxRecordExpense: (orgId, data) => api.post(cfx(orgId, 'expenses/'), data),
    cfxUnposted: (orgId) => api.get(cfx(orgId, 'unposted/')),
    cfxResolveUnposted: (orgId, id) => api.post(cfx(orgId, `unposted/${assertUuid(id)}/resolve/`)),
    cfxSyncBillFX: (orgId) => api.post(cfx(orgId, 'sync/billfx/')),
    cfxTrialBalance: (orgId, query = {}) => api.get(cfx(orgId, 'reports/trial-balance/'), { query }),
    cfxIncomeStatement: (orgId, query = {}) => api.get(cfx(orgId, 'reports/income-statement/'), { query }),
    cfxExportEntries: (orgId, query = {}) => api.download(cfx(orgId, 'exports/entries.csv'), { query }),

    // ScreenTimeFX (tâches et temps)
    stxDashboard: (orgId) => api.get(stx(orgId, 'dashboard/')),
    stxSettings: (orgId) => api.get(stx(orgId, 'settings/')),
    stxUpdateSettings: (orgId, data) => api.patch(stx(orgId, 'settings/'), data),
    stxMembers: (orgId) => api.get(stx(orgId, 'members/')),
    stxProjects: (orgId, query = {}) => api.get(stx(orgId, 'projects/'), { query }),
    stxProject: (orgId, id) => api.get(stxProject(orgId, id)),
    stxCreateProject: (orgId, data) => api.post(stx(orgId, 'projects/'), data),
    stxUpdateProject: (orgId, id, data) => api.patch(stxProject(orgId, id), data),
    stxDeleteProject: (orgId, id) => api.delete(stxProject(orgId, id)),
    stxBoard: (orgId, id) => api.get(stxProject(orgId, id, 'board/')),
    stxProjectMembers: (orgId, id) => api.get(stxProject(orgId, id, 'members/')),
    stxAddProjectMember: (orgId, id, userId) => api.post(stxProject(orgId, id, 'members/'), { user_id: assertUuid(userId) }),
    stxRemoveProjectMember: (orgId, id, userId) => api.delete(stxProject(orgId, id, `members/${assertUuid(userId)}/`)),
    stxCreateTask: (orgId, projectId, data) => api.post(stxProject(orgId, projectId, 'tasks/'), data),
    stxTasks: (orgId, query = {}) => api.get(stx(orgId, 'tasks/'), { query }),
    stxTask: (orgId, id) => api.get(stxTask(orgId, id)),
    stxUpdateTask: (orgId, id, data) => api.patch(stxTask(orgId, id), data),
    stxDeleteTask: (orgId, id) => api.delete(stxTask(orgId, id)),
    stxMoveTask: (orgId, id, status, position) => api.post(stxTask(orgId, id, 'move/'), { status, position }),
    stxComments: (orgId, id) => api.get(stxTask(orgId, id, 'comments/')),
    stxAddComment: (orgId, id, body) => api.post(stxTask(orgId, id, 'comments/'), { body }),
    stxTimeEntries: (orgId, query = {}) => api.get(stx(orgId, 'time-entries/'), { query }),
    stxCreateTimeEntry: (orgId, data) => api.post(stx(orgId, 'time-entries/'), data),
    stxUpdateTimeEntry: (orgId, id, data) => api.patch(stx(orgId, `time-entries/${assertUuid(id)}/`), data),
    stxDeleteTimeEntry: (orgId, id) => api.delete(stx(orgId, `time-entries/${assertUuid(id)}/`)),
    stxTimer: (orgId) => api.get(stx(orgId, 'timer/')),
    stxStartTimer: (orgId, data) => api.post(stx(orgId, 'timer/start/'), data),
    stxStopTimer: (orgId) => api.post(stx(orgId, 'timer/stop/')),
    stxTimesheet: (orgId, query = {}) => api.get(stx(orgId, 'timesheet/'), { query }),
    stxTimeReport: (orgId, query = {}) => api.get(stx(orgId, 'reports/time/'), { query }),
    stxExportTime: (orgId, query = {}) => api.download(stx(orgId, 'exports/time.csv'), { query }),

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
