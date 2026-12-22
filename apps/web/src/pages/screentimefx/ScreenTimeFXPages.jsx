/**
 * ScreenTimeFX — Tâches et temps de l'équipe : aujourd'hui, projets (tableau Kanban), tâches,
 * feuille de temps, rapports, paramètres.
 *
 * Rappels :
 * - le temps est DÉCLARÉ par chacun (minuteur ou saisie) : aucune surveillance, aucune capture ;
 * - un temps ne se modifie que par son auteur, et pas au-delà de la fenêtre de verrouillage ;
 * - les boutons sont masqués selon les permissions pour le confort, mais l'API décide toujours
 *   (visibilité des projets, attribution, auteur, verrouillage, 24 h par jour).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Archive,
  ArrowLeft,
  CalendarDays,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  FolderKanban,
  ListTodo,
  Pencil,
  Play,
  Plus,
  Square,
  Trash2,
  UserMinus,
  Users,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate, useParams, useSearchParams } from 'react-router'

import { Can } from '../../components/layout/guards.jsx'
import { ModuleGate } from '../../components/layout/ModuleGate.jsx'
import {
  Alert,
  Avatar,
  Badge,
  Button,
  Card,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  Modal,
  PageHeader,
  Pagination,
  Select,
  StatCard,
  TabLinks,
  Textarea,
} from '../../components/ui/index.jsx'
import { useApi } from '../../context/ApiContext.jsx'
import { useOrganization } from '../../context/OrganizationContext.jsx'
import { saveBlob } from '../../lib/accounting.js'
import { todayInput } from '../../lib/billing.js'
import { userName } from '../../lib/crm.js'
import { formatDate, formatDateTime } from '../../lib/format.js'
import { useDebouncedValue, useMe } from '../../lib/hooks.js'
import {
  PROJECT_COLORS,
  TASK_PRIORITY,
  TASK_STATUS,
  TASK_STATUS_ORDER,
  addDays,
  dayLabel,
  elapsed,
  formatDuration,
  loadPercent,
  parseDuration,
  weekStart,
} from '../../lib/worktime.js'

export const BASE = '/apps/screentimefx'
const stxKey = (orgId, ...rest) => ['org', orgId, 'stx', ...rest]
const UUID_RE = /^[0-9a-f-]{36}$/i
const taskLink = (task) => `${BASE}/tasks/${task.id}`
const projectLink = (project) => `${BASE}/projects/${project.id}`

function useInvalidateStx() {
  const queryClient = useQueryClient()
  const { orgId } = useOrganization()
  return () => queryClient.invalidateQueries({ queryKey: stxKey(orgId) })
}

function useMembers() {
  const api = useApi()
  const { orgId } = useOrganization()
  return useQuery({ queryKey: stxKey(orgId, 'members'), queryFn: () => api.stxMembers(orgId), staleTime: 60_000 })
}

function useActiveProjects() {
  const api = useApi()
  const { orgId } = useOrganization()
  return useQuery({
    queryKey: stxKey(orgId, 'projects', 'active-all'),
    queryFn: () => api.stxProjects(orgId, { page_size: 100 }),
    staleTime: 30_000,
  })
}

/** Horloge qui avance (affichage du minuteur). */
function useNow(intervalMs = 1000) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs)
    return () => clearInterval(id)
  }, [intervalMs])
  return now
}

const ProjectDot = ({ color }) => <span className="inline-block size-2.5 shrink-0 rounded-full" style={{ backgroundColor: color }} aria-hidden />
const StatusBadge = ({ status }) => <Badge tone={TASK_STATUS[status]?.tone}>{TASK_STATUS[status]?.label ?? status}</Badge>
const PriorityBadge = ({ priority }) => (priority === 'normal' ? null : <Badge tone={TASK_PRIORITY[priority]?.tone}>{TASK_PRIORITY[priority]?.label}</Badge>)

function LoadBar({ minutes, capacity }) {
  const percent = loadPercent(minutes, capacity)
  if (percent === null) return null
  const tone = percent > 110 ? 'bg-red-500' : percent >= 80 ? 'bg-emerald-500' : 'bg-brand-500'
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-ink-100 dark:bg-ink-800" title={`${percent} %`}>
      <div className={`h-full ${tone}`} style={{ width: `${Math.min(percent, 100)}%` }} />
    </div>
  )
}

/* ================================================================== Layout + minuteur */
export function ScreenTimeFXLayout() {
  return (
    <ModuleGate modules="screentimefx" permission="screentimefx.view">
      <ScreenTimeFXShell />
    </ModuleGate>
  )
}

function ScreenTimeFXShell() {
  const { can } = useOrganization()
  const tabs = [
    { to: BASE, label: 'Aujourd’hui', end: true },
    { to: `${BASE}/projects`, label: 'Projets' },
    { to: `${BASE}/tasks`, label: 'Tâches' },
    { to: `${BASE}/timesheet`, label: 'Feuille de temps' },
    { to: `${BASE}/reports`, label: 'Rapports' },
    ...(can('screentimefx.manage') ? [{ to: `${BASE}/settings`, label: 'Paramètres' }] : []),
  ]
  return (
    <>
      <PageHeader title="ScreenTimeFX" description="Les tâches de l’équipe et le temps déclaré par chacun." />
      <Can permission="screentimefx.work"><TimerBar /></Can>
      <TabLinks tabs={tabs} NavLinkComponent={NavLink} />
      <Outlet />
    </>
  )
}

function TimerBar() {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateStx()
  const timer = useQuery({ queryKey: stxKey(orgId, 'timer'), queryFn: () => api.stxTimer(orgId) })
  const stop = useMutation({ mutationFn: () => api.stxStopTimer(orgId), onSettled: invalidate })
  const [starting, setStarting] = useState(false)
  if (timer.isLoading) return null
  const t = timer.data
  return (
    <div className="mb-4">
      <Card>
        <div className="flex flex-wrap items-center gap-3">
          <Clock className={`size-5 ${t ? 'animate-pulse text-emerald-500' : 'text-ink-400'}`} aria-hidden />
          {t ? (
            <>
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-medium">
                  <ProjectDot color={t.project.color} /> {t.project.name}{t.task && <> · <Link className="hover:underline" to={taskLink(t.task)}>{t.task.title}</Link></>}
                </p>
                {t.note && <p className="truncate text-xs text-ink-500">{t.note}</p>}
              </div>
              <RunningClock startedAt={t.started_at} />
              <Button size="sm" variant="danger" icon={Square} loading={stop.isPending} onClick={() => stop.mutate()}>Arrêter</Button>
            </>
          ) : (
            <>
              <p className="flex-1 text-sm text-ink-500">Aucun minuteur en cours.</p>
              <Button size="sm" variant="secondary" icon={Play} onClick={() => setStarting(true)}>Démarrer un minuteur</Button>
            </>
          )}
        </div>
        {stop.error && <div className="mt-3"><Alert>{stop.error.userMessage}</Alert></div>}
      </Card>
      {starting && <StartTimerModal onClose={() => setStarting(false)} />}
    </div>
  )
}

function RunningClock({ startedAt }) {
  const now = useNow()
  return <span className="font-mono text-lg tabular-nums" aria-live="off">{elapsed(startedAt, now)}</span>
}

/** Choix projet + tâche (tâches ouvertes du projet). */
function ProjectTaskFields({ projectId, taskId, onProject, onTask, errors = {} }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const projects = useActiveProjects()
  const tasks = useQuery({
    queryKey: stxKey(orgId, 'tasks', { project: projectId, open: 'true', picker: true }),
    queryFn: () => api.stxTasks(orgId, { project: projectId, open: 'true', page_size: 100 }),
    enabled: UUID_RE.test(projectId ?? ''),
  })
  return (
    <>
      <Select label="Projet" value={projectId} onChange={(e) => { onProject(e.target.value); onTask('') }} error={errors.project_id}
        options={[{ value: '', label: 'Choisir un projet…' }, ...(projects.data?.results ?? []).map((p) => ({ value: p.id, label: p.name }))]} />
      <Select label="Tâche (optionnel)" value={taskId} onChange={(e) => onTask(e.target.value)} error={errors.task_id} disabled={!projectId}
        options={[{ value: '', label: 'Sans tâche précise' }, ...(tasks.data?.results ?? []).map((t) => ({ value: t.id, label: t.title }))]} />
    </>
  )
}

function StartTimerModal({ onClose, initialProject = '', initialTask = '' }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateStx()
  const [projectId, setProjectId] = useState(initialProject)
  const [taskId, setTaskId] = useState(initialTask)
  const [note, setNote] = useState('')
  const start = useMutation({
    mutationFn: () => api.stxStartTimer(orgId, { project_id: projectId, task_id: taskId || null, note: note.trim() }),
    onSuccess: () => { invalidate(); onClose() },
  })
  return (
    <Modal open onClose={onClose} title="Démarrer un minuteur"
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button icon={Play} loading={start.isPending} disabled={!projectId} onClick={() => start.mutate()}>Démarrer</Button></>}>
      <div className="space-y-4">
        {start.error && <Alert>{start.error.userMessage}</Alert>}
        <ProjectTaskFields projectId={projectId} taskId={taskId} onProject={setProjectId} onTask={setTaskId} errors={start.error?.fieldErrors} />
        <Input label="Note (optionnel)" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} />
        <p className="text-xs text-ink-400">Le minuteur ne mesure que le temps entre « Démarrer » et « Arrêter » : aucune activité n’est enregistrée.</p>
      </div>
    </Modal>
  )
}

/* ================================================================== Aujourd'hui */
export function ScreenTimeFXDashboard() {
  const api = useApi()
  const { orgId } = useOrganization()
  const dashboard = useQuery({ queryKey: stxKey(orgId, 'dashboard'), queryFn: () => api.stxDashboard(orgId) })
  const myTasks = useQuery({
    queryKey: stxKey(orgId, 'tasks', { assignee: 'me', open: 'true', dash: true }),
    queryFn: () => api.stxTasks(orgId, { assignee: 'me', open: 'true', page_size: 10 }),
  })
  if (dashboard.isLoading) return <LoadingState />
  if (dashboard.error) return <ErrorState error={dashboard.error} onRetry={dashboard.refetch} />
  const d = dashboard.data
  const weekCapacity = d.workday_minutes * 5
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard label="Mes tâches ouvertes" value={d.me.open_tasks} hint={`${d.me.due_this_week} à rendre cette semaine`} icon={ListTodo} />
        <StatCard label="En retard" value={d.me.overdue} hint="Échéance dépassée" icon={CalendarDays} />
        <StatCard label="Temps aujourd’hui" value={formatDuration(d.me.minutes_today)} hint={`Journée de référence : ${formatDuration(d.workday_minutes)}`} icon={Clock} />
        <StatCard label="Temps cette semaine" value={formatDuration(d.me.minutes_week)} hint={`sur ${formatDuration(weekCapacity)} prévues`} icon={Clock} />
      </div>
      <Card>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="font-semibold">Mes tâches</h2>
          <Link to={`${BASE}/tasks`} className="text-sm text-brand-600 hover:underline">Tout voir</Link>
        </div>
        {myTasks.data?.results?.length === 0 && <EmptyState icon={ListTodo} title="Rien à faire pour l’instant" description="Les tâches qui vous sont attribuées apparaîtront ici." />}
        <TaskMiniList tasks={myTasks.data?.results} today={d.today} />
      </Card>
      {d.team && <TeamOverview team={d.team} capacity={weekCapacity} />}
    </div>
  )
}

function TaskMiniList({ tasks, today }) {
  if (!tasks?.length) return null
  return (
    <ul className="divide-y divide-ink-100 dark:divide-ink-800">
      {tasks.map((t) => (
        <li key={t.id} className="flex flex-wrap items-center gap-3 py-2.5 text-sm">
          <ProjectDot color={t.project.color} />
          <div className="min-w-0 flex-1">
            <Link to={taskLink(t)} className="font-medium hover:underline">{t.title}</Link>
            <p className="truncate text-xs text-ink-500">{t.project.name}{t.due_date && ` · échéance ${formatDate(t.due_date)}`}</p>
          </div>
          {t.due_date && t.due_date < today && t.status !== 'done' && <Badge tone="danger">En retard</Badge>}
          <PriorityBadge priority={t.priority} />
          <StatusBadge status={t.status} />
        </li>
      ))}
    </ul>
  )
}

function TeamOverview({ team, capacity }) {
  return (
    <div className="grid gap-6 lg:grid-cols-3">
      <Card>
        <h2 className="mb-3 font-semibold">Équipe — tâches</h2>
        <dl className="space-y-2 text-sm">
          {TASK_STATUS_ORDER.map((s) => (
            <div key={s} className="flex justify-between"><dt><StatusBadge status={s} /></dt><dd className="font-semibold">{team.tasks_by_status[s]}</dd></div>
          ))}
          <div className="flex justify-between border-t border-ink-100 pt-2 dark:border-ink-800"><dt className="text-ink-500">En retard</dt><dd className="font-semibold text-red-600">{team.overdue}</dd></div>
          <div className="flex justify-between"><dt className="text-ink-500">Non attribuées</dt><dd className="font-semibold">{team.unassigned}</dd></div>
        </dl>
      </Card>
      <Card>
        <h2 className="mb-1 font-semibold">Équipe — temps déclaré cette semaine</h2>
        <p className="mb-3 text-xs text-ink-400">Temps déclaré par chacun, comparé à la semaine de référence. Indicateur de charge, pas de contrôle.</p>
        <ul className="space-y-3 text-sm">
          {team.members.map((m) => (
            <li key={m.user.id}>
              <div className="mb-1 flex items-center justify-between gap-2">
                <Link to={`${BASE}/timesheet?user=${m.user.id}`} className="truncate hover:underline">{m.user.full_name}</Link>
                <span className="text-xs text-ink-500">{formatDuration(m.minutes_week)} · {m.open_tasks} tâche(s){m.overdue > 0 && <span className="text-red-600"> · {m.overdue} en retard</span>}</span>
              </div>
              <LoadBar minutes={m.minutes_week} capacity={capacity} />
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <h2 className="mb-3 font-semibold">Projets — temps cette semaine</h2>
        {team.projects_week.length === 0 && <p className="text-sm text-ink-400">Aucun temps déclaré cette semaine.</p>}
        <ul className="space-y-2 text-sm">
          {team.projects_week.map((p) => (
            <li key={p.id} className="flex items-center justify-between gap-2">
              <Link to={`${BASE}/projects/${p.id}`} className="flex min-w-0 items-center gap-2 hover:underline"><ProjectDot color={p.color} /><span className="truncate">{p.name}</span></Link>
              <span className="font-semibold">{formatDuration(p.minutes)}</span>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  )
}

/* ================================================================== Projets */
export function ProjectsPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const [archived, setArchived] = useState(false)
  const [term, setTerm] = useState('')
  const [creating, setCreating] = useState(false)
  const [page, setPage] = useState(1)
  const q = useDebouncedValue(term.trim())
  const filters = { status: archived ? 'archived' : 'active', q, page }
  const projects = useQuery({ queryKey: stxKey(orgId, 'projects', filters), queryFn: () => api.stxProjects(orgId, filters), placeholderData: (p) => p })
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1"><Input label="Rechercher" value={term} onChange={(e) => { setTerm(e.target.value); setPage(1) }} placeholder="Nom du projet…" /></div>
        <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={archived} onChange={(e) => { setArchived(e.target.checked); setPage(1) }} /> Projets archivés</label>
        <Can permission="screentimefx.manage"><Button icon={Plus} onClick={() => setCreating(true)}>Projet</Button></Can>
      </div>
      {projects.isLoading && <LoadingState />}
      {projects.error && <ErrorState error={projects.error} onRetry={projects.refetch} />}
      {projects.data?.results?.length === 0 && (
        <EmptyState icon={FolderKanban} title="Aucun projet" description="Un responsable crée les projets et y ajoute les collaborateurs." />
      )}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {(projects.data?.results ?? []).map((p) => (
          <Link key={p.id} to={projectLink(p)} className="block">
            <Card>
              <div className="flex items-center gap-2"><ProjectDot color={p.color} /><h3 className="truncate font-semibold">{p.name}</h3></div>
              {p.description && <p className="mt-1 line-clamp-2 text-sm text-ink-500">{p.description}</p>}
              <p className="mt-3 text-xs text-ink-500">{p.open_tasks} tâche(s) ouverte(s) · {p.done_tasks} terminée(s) · {p.members_count} membre(s)</p>
              {p.owner && <p className="mt-1 text-xs text-ink-400">Responsable : {userName(p.owner)}</p>}
            </Card>
          </Link>
        ))}
      </div>
      <Pagination page={page} data={projects.data} onPage={setPage} />
      {creating && <ProjectModal onClose={() => setCreating(false)} />}
    </div>
  )
}

function ProjectModal({ project, onClose }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const navigate = useNavigate()
  const invalidate = useInvalidateStx()
  const members = useMembers()
  const me = useMe()
  const [form, setForm] = useState({
    name: project?.name ?? '', description: project?.description ?? '', color: project?.color ?? PROJECT_COLORS[0],
    owner_id: project?.owner?.id ?? '', member_ids: [],
  })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const toggle = (id) => setForm((f) => ({ ...f, member_ids: f.member_ids.includes(id) ? f.member_ids.filter((x) => x !== id) : [...f.member_ids, id] }))
  const save = useMutation({
    mutationFn: () => {
      const base = { name: form.name.trim(), description: form.description.trim(), color: form.color }
      if (project) return api.stxUpdateProject(orgId, project.id, { ...base, ...(form.owner_id ? { owner_id: form.owner_id } : {}) })
      return api.stxCreateProject(orgId, { ...base, member_ids: form.member_ids, ...(form.owner_id ? { owner_id: form.owner_id } : {}) })
    },
    onSuccess: (saved) => { invalidate(); onClose(); if (!project) navigate(projectLink(saved)) },
  })
  const errors = save.error?.fieldErrors ?? {}
  const others = (members.data ?? []).filter((m) => m.id !== me.data?.id)
  return (
    <Modal open onClose={onClose} title={project ? 'Modifier le projet' : 'Nouveau projet'}
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} disabled={form.name.trim().length < 2} onClick={() => save.mutate()}>Enregistrer</Button></>}>
      <div className="space-y-4">
        {save.error && !Object.keys(errors).length && <Alert>{save.error.userMessage}</Alert>}
        <Input label="Nom" value={form.name} maxLength={150} onChange={set('name')} error={errors.name} />
        <Textarea label="Description" value={form.description} maxLength={2000} onChange={set('description')} error={errors.description} />
        <fieldset>
          <legend className="mb-2 text-sm font-medium">Couleur</legend>
          <div className="flex flex-wrap gap-2">
            {PROJECT_COLORS.map((c) => (
              <button key={c} type="button" aria-label={`Couleur ${c}`} aria-pressed={form.color === c} onClick={() => setForm((f) => ({ ...f, color: c }))}
                className={`size-7 rounded-full ring-offset-2 ${form.color === c ? 'ring-2 ring-ink-900 dark:ring-white' : ''}`} style={{ backgroundColor: c }} />
            ))}
          </div>
        </fieldset>
        <Select label="Responsable" value={form.owner_id} onChange={set('owner_id')} error={errors.owner_id}
          options={[{ value: '', label: project ? '— inchangé —' : 'Moi' }, ...(members.data ?? []).map((m) => ({ value: m.id, label: userName(m) }))]} />
        {!project && others.length > 0 && (
          <fieldset>
            <legend className="mb-2 text-sm font-medium">Collaborateurs</legend>
            <div className="grid max-h-48 gap-1 overflow-y-auto sm:grid-cols-2">
              {others.map((m) => (
                <label key={m.id} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={form.member_ids.includes(m.id)} onChange={() => toggle(m.id)} /> {userName(m)}
                </label>
              ))}
            </div>
          </fieldset>
        )}
      </div>
    </Modal>
  )
}

/* ================================================================== Tableau Kanban */
export function ProjectBoardPage() {
  const { projectId } = useParams()
  const api = useApi()
  const { orgId, can } = useOrganization()
  const navigate = useNavigate()
  const invalidate = useInvalidateStx()
  const valid = UUID_RE.test(projectId)
  const board = useQuery({ queryKey: stxKey(orgId, 'board', projectId), queryFn: () => api.stxBoard(orgId, projectId), enabled: valid })
  const move = useMutation({ mutationFn: ({ id, status, position }) => api.stxMoveTask(orgId, id, status, position), onSettled: invalidate })
  const update = useMutation({ mutationFn: (data) => api.stxUpdateProject(orgId, projectId, data), onSuccess: invalidate })
  const remove = useMutation({ mutationFn: () => api.stxDeleteProject(orgId, projectId), onSuccess: () => { invalidate(); navigate(`${BASE}/projects`) } })
  const [dialog, setDialog] = useState(null)
  const [dragged, setDragged] = useState(null)

  if (!valid) return <EmptyState title="Projet introuvable" />
  if (board.isLoading) return <LoadingState />
  if (board.error) return <ErrorState error={board.error} onRetry={board.refetch} />
  const { project, columns } = board.data
  const archived = project.status === 'archived'
  const canMove = can('screentimefx.work') && !archived
  const drop = (status, position) => {
    if (dragged) move.mutate({ id: dragged, status, position })
    setDragged(null)
  }
  const actionError = move.error || update.error || remove.error

  return (
    <div className="space-y-4">
      <Link to={`${BASE}/projects`} className="inline-flex items-center gap-1 text-sm text-ink-500 hover:underline"><ArrowLeft className="size-4" />Projets</Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="flex items-center gap-2 text-lg font-semibold"><ProjectDot color={project.color} />{project.name}{archived && <Badge>Archivé</Badge>}</h2>
          {project.description && <p className="max-w-2xl text-sm text-ink-500">{project.description}</p>}
          <p className="text-xs text-ink-400">{project.owner && `Responsable : ${userName(project.owner)} · `}{project.members_count} membre(s)</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" icon={Users} onClick={() => setDialog('members')}>Membres</Button>
          <Can permission="screentimefx.manage">
            {!archived && <Button size="sm" variant="secondary" icon={Pencil} onClick={() => setDialog('edit')}>Modifier</Button>}
            <Button size="sm" variant="ghost" icon={Archive} loading={update.isPending} onClick={() => update.mutate({ status: archived ? 'active' : 'archived' })}>{archived ? 'Réactiver' : 'Archiver'}</Button>
            <Button size="sm" variant="ghost" icon={Trash2} onClick={() => setDialog('delete')}>Supprimer</Button>
          </Can>
        </div>
      </div>
      {actionError && <Alert>{actionError.userMessage}</Alert>}
      {archived && <Alert tone="info">Projet archivé : consultation seule. Réactivez-le pour reprendre le travail.</Alert>}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {TASK_STATUS_ORDER.map((status) => (
          <section key={status} aria-label={TASK_STATUS[status].label}
            onDragOver={(e) => { if (canMove) e.preventDefault() }}
            onDrop={(e) => { e.preventDefault(); drop(status, columns[status].length) }}
            className="min-h-40 rounded-xl bg-ink-50 p-3 dark:bg-ink-900/50">
            <h3 className="mb-3 flex items-center justify-between text-sm font-semibold">
              <span>{TASK_STATUS[status].label}</span><span className="text-ink-400">{columns[status].length}</span>
            </h3>
            <ul className="space-y-2">
              {columns[status].map((task, index) => (
                <li key={task.id} draggable={canMove}
                  onDragStart={(e) => { setDragged(task.id); e.dataTransfer.effectAllowed = 'move' }}
                  onDragEnd={() => setDragged(null)}
                  onDrop={(e) => { e.preventDefault(); e.stopPropagation(); drop(status, index) }}
                  className={`rounded-lg bg-white p-3 text-sm shadow-sm ring-1 ring-ink-100 dark:bg-ink-900 dark:ring-ink-800 ${canMove ? 'cursor-grab' : ''} ${dragged === task.id ? 'opacity-50' : ''}`}>
                  <Link to={taskLink(task)} className="font-medium hover:underline">{task.title}</Link>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5 text-xs text-ink-500">
                    <PriorityBadge priority={task.priority} />
                    {task.due_date && <span>{formatDate(task.due_date)}</span>}
                    {task.spent_minutes > 0 && <span>· {formatDuration(task.spent_minutes)}{task.estimate_minutes ? ` / ${formatDuration(task.estimate_minutes)}` : ''}</span>}
                    {task.comments_count > 0 && <span>· {task.comments_count} comm.</span>}
                    <span className="ml-auto">{task.assignee ? <Avatar name={userName(task.assignee)} src={task.assignee.avatar_url} size="sm" /> : <span className="italic">non attribuée</span>}</span>
                  </div>
                  {canMove && (
                    <label className="sr-only" htmlFor={`move-${task.id}`}>Déplacer {task.title}</label>
                  )}
                  {canMove && (
                    <select id={`move-${task.id}`} value={status} onChange={(e) => move.mutate({ id: task.id, status: e.target.value, position: 0 })}
                      className="mt-2 w-full rounded border-0 bg-transparent p-0 text-xs text-ink-400 md:hidden">
                      {TASK_STATUS_ORDER.map((s) => <option key={s} value={s}>{TASK_STATUS[s].label}</option>)}
                    </select>
                  )}
                </li>
              ))}
            </ul>
            {canMove && status !== 'done' && <QuickAddTask projectId={project.id} status={status} />}
          </section>
        ))}
      </div>
      {dialog === 'edit' && <ProjectModal project={project} onClose={() => setDialog(null)} />}
      {dialog === 'members' && <MembersModal project={project} onClose={() => setDialog(null)} />}
      {dialog === 'delete' && (
        <Modal open onClose={() => setDialog(null)} title="Supprimer le projet ?"
          footer={<><Button variant="secondary" onClick={() => setDialog(null)}>Annuler</Button><Button variant="danger" loading={remove.isPending} onClick={() => remove.mutate()}>Supprimer</Button></>}>
          <p className="text-sm">Le projet et ses tâches seront supprimés. Impossible si du temps y a été déclaré : archivez-le dans ce cas.</p>
          {remove.error && <div className="mt-3"><Alert>{remove.error.userMessage}</Alert></div>}
        </Modal>
      )}
    </div>
  )
}

function QuickAddTask({ projectId, status }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateStx()
  const [title, setTitle] = useState('')
  const create = useMutation({
    mutationFn: () => api.stxCreateTask(orgId, projectId, { title: title.trim(), status }),
    onSuccess: () => { setTitle(''); invalidate() },
  })
  return (
    <form className="mt-2" onSubmit={(e) => { e.preventDefault(); if (title.trim().length >= 2) create.mutate() }}>
      <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} placeholder="+ Ajouter une tâche"
        aria-label={`Ajouter une tâche dans ${TASK_STATUS[status].label}`}
        className="w-full rounded-lg border-0 bg-transparent px-2 py-1.5 text-sm placeholder:text-ink-400 focus:bg-white focus:ring-1 focus:ring-brand-500 dark:focus:bg-ink-900" />
      {create.error && <p className="mt-1 text-xs text-red-600">{create.error.userMessage}</p>}
    </form>
  )
}

function MembersModal({ project, onClose }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateStx()
  const all = useMembers()
  const members = useQuery({ queryKey: stxKey(orgId, 'project-members', project.id), queryFn: () => api.stxProjectMembers(orgId, project.id) })
  const [userId, setUserId] = useState('')
  const add = useMutation({ mutationFn: () => api.stxAddProjectMember(orgId, project.id, userId), onSuccess: () => { setUserId(''); invalidate() } })
  const remove = useMutation({ mutationFn: (id) => api.stxRemoveProjectMember(orgId, project.id, id), onSuccess: invalidate })
  const memberIds = new Set((members.data ?? []).map((m) => m.id))
  const candidates = (all.data ?? []).filter((m) => !memberIds.has(m.id))
  const manage = can('screentimefx.manage') && project.status === 'active'
  const error = add.error || remove.error
  return (
    <Modal open onClose={onClose} title={`Membres — ${project.name}`} footer={<Button variant="secondary" onClick={onClose}>Fermer</Button>}>
      <div className="space-y-4">
        {error && <Alert>{error.userMessage}</Alert>}
        {members.isLoading && <LoadingState />}
        <ul className="divide-y divide-ink-100 dark:divide-ink-800">
          {(members.data ?? []).map((m) => (
            <li key={m.id} className="flex items-center gap-3 py-2 text-sm">
              <Avatar name={userName(m)} src={m.avatar_url} size="sm" />
              <span className="flex-1">{userName(m)}{project.owner?.id === m.id && <span className="text-ink-400"> · responsable</span>}</span>
              {manage && project.owner?.id !== m.id && (
                <Button size="sm" variant="ghost" icon={UserMinus} aria-label={`Retirer ${userName(m)}`} onClick={() => remove.mutate(m.id)} />
              )}
            </li>
          ))}
        </ul>
        {manage && candidates.length > 0 && (
          <div className="flex items-end gap-2">
            <div className="flex-1">
              <Select label="Ajouter un collaborateur" value={userId} onChange={(e) => setUserId(e.target.value)}
                options={[{ value: '', label: 'Choisir…' }, ...candidates.map((m) => ({ value: m.id, label: userName(m) }))]} />
            </div>
            <Button icon={Plus} loading={add.isPending} disabled={!userId} onClick={() => add.mutate()}>Ajouter</Button>
          </div>
        )}
        <p className="text-xs text-ink-400">Retirer un membre libère ses tâches ouvertes du projet ; ses temps déclarés sont conservés.</p>
      </div>
    </Modal>
  )
}

/* ================================================================== Tâches */
export function TasksPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const projects = useActiveProjects()
  const [assignee, setAssignee] = useState('me')
  const [project, setProject] = useState('')
  const [status, setStatus] = useState('open')
  const [overdue, setOverdue] = useState(false)
  const [term, setTerm] = useState('')
  const [page, setPage] = useState(1)
  const q = useDebouncedValue(term.trim())
  const filters = {
    assignee: assignee || undefined, project: project || undefined, q, page,
    open: status === 'open' ? 'true' : undefined, status: status && status !== 'open' ? status : undefined,
    overdue: overdue ? 'true' : undefined,
  }
  const tasks = useQuery({ queryKey: stxKey(orgId, 'tasks', filters), queryFn: () => api.stxTasks(orgId, filters), placeholderData: (p) => p })
  const reset = (fn) => (e) => { fn(e.target.type === 'checkbox' ? e.target.checked : e.target.value); setPage(1) }
  const columns = [
    { key: 'title', header: 'Tâche', render: (t) => <Link to={taskLink(t)} className="font-medium hover:underline">{t.title}</Link> },
    { key: 'project', header: 'Projet', className: 'hidden md:table-cell', render: (t) => <span className="flex items-center gap-2"><ProjectDot color={t.project.color} />{t.project.name}</span> },
    { key: 'assignee', header: 'Attribuée à', className: 'hidden lg:table-cell', render: (t) => (t.assignee ? userName(t.assignee) : '—') },
    { key: 'due', header: 'Échéance', render: (t) => formatDate(t.due_date) },
    { key: 'spent', header: 'Temps', className: 'hidden text-right sm:table-cell', render: (t) => formatDuration(t.spent_minutes) },
    { key: 'priority', header: '', className: 'hidden sm:table-cell', render: (t) => <PriorityBadge priority={t.priority} /> },
    { key: 'status', header: 'Statut', render: (t) => <StatusBadge status={t.status} /> },
  ]
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="min-w-48 flex-1"><Input label="Rechercher" value={term} onChange={reset(setTerm)} placeholder="Titre de la tâche…" /></div>
        <div className="w-44">
          <Select label="Attribuées" value={assignee} onChange={reset(setAssignee)}
            options={[{ value: 'me', label: 'À moi' }, { value: 'unassigned', label: 'Non attribuées' }, { value: '', label: 'Tout le monde' }]} />
        </div>
        <div className="w-48">
          <Select label="Projet" value={project} onChange={reset(setProject)}
            options={[{ value: '', label: 'Tous' }, ...(projects.data?.results ?? []).map((p) => ({ value: p.id, label: p.name }))]} />
        </div>
        <div className="w-40">
          <Select label="Statut" value={status} onChange={reset(setStatus)}
            options={[{ value: 'open', label: 'Ouvertes' }, { value: '', label: 'Toutes' }, ...TASK_STATUS_ORDER.map((s) => ({ value: s, label: TASK_STATUS[s].label }))]} />
        </div>
        <label className="flex items-center gap-2 pb-2 text-sm"><input type="checkbox" checked={overdue} onChange={reset(setOverdue)} /> En retard</label>
      </div>
      {tasks.isLoading && <LoadingState />}
      {tasks.error && <ErrorState error={tasks.error} onRetry={tasks.refetch} />}
      {tasks.data && <DataTable columns={columns} rows={tasks.data.results} empty={<EmptyState icon={ListTodo} title="Aucune tâche" description="Modifiez les filtres ou créez une tâche depuis un projet." />} />}
      <Pagination page={page} data={tasks.data} onPage={setPage} />
    </Card>
  )
}

export function TaskPage() {
  const { taskId } = useParams()
  const api = useApi()
  const { orgId, can } = useOrganization()
  const navigate = useNavigate()
  const invalidate = useInvalidateStx()
  const valid = UUID_RE.test(taskId)
  const task = useQuery({ queryKey: stxKey(orgId, 'task', taskId), queryFn: () => api.stxTask(orgId, taskId), enabled: valid })
  const time = useQuery({ queryKey: stxKey(orgId, 'time', { task: taskId }), queryFn: () => api.stxTimeEntries(orgId, { task: taskId, page_size: 50 }), enabled: valid })
  const remove = useMutation({ mutationFn: () => api.stxDeleteTask(orgId, taskId), onSuccess: () => { invalidate(); navigate(`${BASE}/tasks`) } })
  const [dialog, setDialog] = useState(null)

  if (!valid) return <EmptyState title="Tâche introuvable" />
  if (task.isLoading) return <LoadingState />
  if (task.error) return <ErrorState error={task.error} onRetry={task.refetch} />
  const t = task.data
  const editable = can('screentimefx.work') && t.project.status === 'active'
  return (
    <div className="space-y-6">
      <Link to={projectLink(t.project)} className="inline-flex items-center gap-1 text-sm text-ink-500 hover:underline"><ArrowLeft className="size-4" /><ProjectDot color={t.project.color} />{t.project.name}</Link>
      {remove.error && <Alert>{remove.error.userMessage}</Alert>}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          {editable ? <TaskForm key={t.updated_at} task={t} /> : (
            <Card>
              <h2 className="text-lg font-semibold">{t.title}</h2>
              <p className="mt-2 whitespace-pre-line text-sm text-ink-600 dark:text-ink-300">{t.description || 'Pas de description.'}</p>
            </Card>
          )}
          <CommentsCard task={t} editable={editable} />
        </div>
        <div className="space-y-6">
          <Card>
            <dl className="space-y-2 text-sm">
              <div className="flex justify-between"><dt className="text-ink-500">Statut</dt><dd><StatusBadge status={t.status} /></dd></div>
              <div className="flex justify-between"><dt className="text-ink-500">Temps passé</dt><dd className="font-semibold">{formatDuration(t.spent_minutes)}{t.estimate_minutes ? ` / ${formatDuration(t.estimate_minutes)} prévues` : ''}</dd></div>
              {t.estimate_minutes > 0 && <LoadBar minutes={t.spent_minutes} capacity={t.estimate_minutes} />}
              <div className="flex justify-between"><dt className="text-ink-500">Créée</dt><dd>{formatDateTime(t.created_at)}{t.created_by && ` par ${userName(t.created_by)}`}</dd></div>
              {t.completed_at && <div className="flex justify-between"><dt className="text-ink-500">Terminée</dt><dd>{formatDateTime(t.completed_at)}{t.completed_by && ` par ${userName(t.completed_by)}`}</dd></div>}
            </dl>
            {editable && (
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" variant="secondary" icon={Play} onClick={() => setDialog('timer')}>Minuteur</Button>
                <Button size="sm" variant="secondary" icon={Plus} onClick={() => setDialog('time')}>Déclarer du temps</Button>
                <Can permission="screentimefx.manage"><Button size="sm" variant="ghost" icon={Trash2} loading={remove.isPending} onClick={() => remove.mutate()}>Supprimer</Button></Can>
              </div>
            )}
          </Card>
          <Card>
            <h3 className="mb-2 font-semibold">Temps déclarés</h3>
            {time.data?.results?.length === 0 && <p className="text-sm text-ink-400">Aucun temps sur cette tâche.</p>}
            <ul className="divide-y divide-ink-100 text-sm dark:divide-ink-800">
              {(time.data?.results ?? []).filter((e) => !e.is_running).map((e) => (
                <li key={e.id} className="flex justify-between gap-2 py-2">
                  <span className="min-w-0"><span className="block truncate">{userName(e.user)}</span><span className="text-xs text-ink-500">{formatDate(e.date)}{e.note && ` · ${e.note}`}</span></span>
                  <span className="font-semibold">{formatDuration(e.minutes)}</span>
                </li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
      {dialog === 'timer' && <StartTimerModal initialProject={t.project.id} initialTask={t.id} onClose={() => setDialog(null)} />}
      {dialog === 'time' && <TimeEntryModal initial={{ project_id: t.project.id, task_id: t.id }} onClose={() => setDialog(null)} />}
    </div>
  )
}

function TaskForm({ task }) {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const invalidate = useInvalidateStx()
  const me = useMe()
  const projectMembers = useQuery({
    queryKey: stxKey(orgId, 'project-members', task.project.id),
    queryFn: () => api.stxProjectMembers(orgId, task.project.id),
    enabled: can('screentimefx.manage'),
  })
  const [form, setForm] = useState({
    title: task.title, description: task.description, status: task.status, priority: task.priority,
    assignee_id: task.assignee?.id ?? '', due_date: task.due_date ?? '',
    estimate: task.estimate_minutes ? formatDuration(task.estimate_minutes).replace(/\s/g, '') : '',
  })
  const set = (field) => (e) => setForm((f) => ({ ...f, [field]: e.target.value }))
  const estimate = form.estimate.trim() ? parseDuration(form.estimate) : null
  const estimateInvalid = form.estimate.trim() !== '' && estimate === null
  const save = useMutation({
    mutationFn: () => api.stxUpdateTask(orgId, task.id, {
      title: form.title.trim(), description: form.description, status: form.status, priority: form.priority,
      assignee_id: form.assignee_id || null, due_date: form.due_date || null, estimate_minutes: estimate,
    }),
    onSuccess: invalidate,
  })
  const errors = save.error?.fieldErrors ?? {}
  // Attribution : un responsable choisit parmi les membres du projet ; sinon soi-même ou personne.
  const assigneeOptions = can('screentimefx.manage')
    ? (projectMembers.data ?? []).map((m) => ({ value: m.id, label: userName(m) }))
    : [...(me.data ? [{ value: me.data.id, label: 'Moi' }] : []),
      ...(task.assignee && task.assignee.id !== me.data?.id ? [{ value: task.assignee.id, label: userName(task.assignee) }] : [])]
  return (
    <Card>
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <div className="sm:col-span-2"><Input label="Titre" value={form.title} maxLength={200} onChange={set('title')} error={errors.title} /></div>
        <div className="sm:col-span-2"><Textarea label="Description" rows={5} value={form.description} maxLength={5000} onChange={set('description')} error={errors.description} /></div>
        <Select label="Statut" value={form.status} onChange={set('status')} options={TASK_STATUS_ORDER.map((s) => ({ value: s, label: TASK_STATUS[s].label }))} />
        <Select label="Priorité" value={form.priority} onChange={set('priority')} options={Object.entries(TASK_PRIORITY).map(([value, p]) => ({ value, label: p.label }))} />
        <Select label="Attribuée à" value={form.assignee_id} onChange={set('assignee_id')} error={errors.assignee_id}
          options={[{ value: '', label: 'Personne' }, ...assigneeOptions]} />
        <Input label="Échéance" type="date" value={form.due_date} onChange={set('due_date')} error={errors.due_date} />
        <Input label="Estimation" value={form.estimate} onChange={set('estimate')} placeholder="ex. 2h, 1h30, 45m"
          error={estimateInvalid ? 'Durée non reconnue (ex. 2h, 1h30, 45m).' : errors.estimate_minutes} />
      </div>
      <div className="mt-4 flex justify-end">
        <Button loading={save.isPending} disabled={form.title.trim().length < 2 || estimateInvalid} onClick={() => save.mutate()}>Enregistrer</Button>
      </div>
    </Card>
  )
}

function CommentsCard({ task, editable }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const queryClient = useQueryClient()
  const comments = useQuery({ queryKey: stxKey(orgId, 'comments', task.id), queryFn: () => api.stxComments(orgId, task.id) })
  const [body, setBody] = useState('')
  const add = useMutation({
    mutationFn: () => api.stxAddComment(orgId, task.id, body.trim()),
    onSuccess: () => { setBody(''); queryClient.invalidateQueries({ queryKey: stxKey(orgId, 'comments', task.id) }) },
  })
  return (
    <Card>
      <h3 className="mb-3 font-semibold">Commentaires</h3>
      {comments.data?.length === 0 && <p className="text-sm text-ink-400">Aucun commentaire.</p>}
      <ul className="space-y-3">
        {(comments.data ?? []).map((c) => (
          <li key={c.id} className="flex gap-3 text-sm">
            <Avatar name={c.author ? userName(c.author) : '?'} src={c.author?.avatar_url} size="sm" />
            <div className="min-w-0">
              <p className="text-xs text-ink-500">{c.author ? userName(c.author) : 'Ancien membre'} · {formatDateTime(c.created_at)}</p>
              <p className="whitespace-pre-line">{c.body}</p>
            </div>
          </li>
        ))}
      </ul>
      {editable && (
        <div className="mt-4 space-y-2">
          <Textarea label="Ajouter un commentaire" value={body} maxLength={2000} onChange={(e) => setBody(e.target.value)} />
          {add.error && <Alert>{add.error.userMessage}</Alert>}
          <div className="flex justify-end"><Button size="sm" loading={add.isPending} disabled={!body.trim()} onClick={() => add.mutate()}>Publier</Button></div>
        </div>
      )}
    </Card>
  )
}

/* ================================================================== Feuille de temps */
function TimeEntryModal({ entry, initial = {}, onClose }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateStx()
  const [projectId, setProjectId] = useState(entry?.project.id ?? initial.project_id ?? '')
  const [taskId, setTaskId] = useState(entry?.task?.id ?? initial.task_id ?? '')
  const [date, setDate] = useState(entry?.date ?? initial.date ?? todayInput())
  const [duration, setDuration] = useState(entry ? formatDuration(entry.minutes).replace(/\s/g, '') : '')
  const [note, setNote] = useState(entry?.note ?? '')
  const minutes = parseDuration(duration)
  const save = useMutation({
    mutationFn: () => {
      const data = { project_id: projectId, task_id: taskId || null, date, minutes, note: note.trim() }
      return entry ? api.stxUpdateTimeEntry(orgId, entry.id, data) : api.stxCreateTimeEntry(orgId, data)
    },
    onSuccess: () => { invalidate(); onClose() },
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Modal open onClose={onClose} title={entry ? 'Modifier le temps' : 'Déclarer du temps'}
      footer={<><Button variant="secondary" onClick={onClose}>Annuler</Button><Button loading={save.isPending} disabled={!projectId || !minutes || !date} onClick={() => save.mutate()}>Enregistrer</Button></>}>
      <div className="grid gap-4 sm:grid-cols-2">
        {save.error && !Object.keys(errors).length && <div className="sm:col-span-2"><Alert>{save.error.userMessage}</Alert></div>}
        <ProjectTaskFields projectId={projectId} taskId={taskId} onProject={setProjectId} onTask={setTaskId} errors={errors} />
        <Input label="Date" type="date" max={todayInput()} value={date} onChange={(e) => setDate(e.target.value)} error={errors.date} />
        <Input label="Durée" value={duration} onChange={(e) => setDuration(e.target.value)} placeholder="ex. 1h30, 45m, 1:15"
          error={duration && !minutes ? 'Durée non reconnue (1 min à 24 h).' : errors.minutes}
          hint={minutes ? formatDuration(minutes) : undefined} />
        <div className="sm:col-span-2"><Input label="Note (optionnel)" value={note} maxLength={500} onChange={(e) => setNote(e.target.value)} error={errors.note} /></div>
      </div>
    </Modal>
  )
}

export function TimesheetPage() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const me = useMe()
  const members = useMembers()
  const invalidate = useInvalidateStx()
  const [params] = useSearchParams()
  const [userId, setUserId] = useState(UUID_RE.test(params.get('user') ?? '') ? params.get('user') : '')
  const [week, setWeek] = useState(() => weekStart(todayInput()))
  const [dialog, setDialog] = useState(null)
  const query = { week, ...(userId ? { user: userId } : {}) }
  const sheet = useQuery({ queryKey: stxKey(orgId, 'timesheet', query), queryFn: () => api.stxTimesheet(orgId, query), placeholderData: (p) => p })
  const isMine = !userId || userId === me.data?.id
  const entries = useQuery({
    queryKey: stxKey(orgId, 'time', { user: 'me', from: week }),
    queryFn: () => api.stxTimeEntries(orgId, { user: 'me', from: week, to: addDays(week, 6), page_size: 100 }),
    enabled: isMine,
  })
  const remove = useMutation({ mutationFn: (id) => api.stxDeleteTimeEntry(orgId, id), onSuccess: invalidate })
  const s = sheet.data

  return (
    <div className="space-y-6">
      <Card>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <div className="flex items-center gap-1">
            <Button size="sm" variant="secondary" icon={ChevronLeft} aria-label="Semaine précédente" onClick={() => setWeek((w) => addDays(w, -7))} />
            <Button size="sm" variant="secondary" onClick={() => setWeek(weekStart(todayInput()))}>Cette semaine</Button>
            <Button size="sm" variant="secondary" icon={ChevronRight} aria-label="Semaine suivante" onClick={() => setWeek((w) => addDays(w, 7))} />
          </div>
          <p className="text-sm font-medium">Semaine du {formatDate(week)}</p>
          {can('screentimefx.view_all') && (
            <div className="ml-auto w-56">
              <Select label="Collaborateur" value={userId} onChange={(e) => setUserId(e.target.value)}
                options={[{ value: '', label: 'Moi' }, ...(members.data ?? []).filter((m) => m.id !== me.data?.id).map((m) => ({ value: m.id, label: userName(m) }))]} />
            </div>
          )}
          {isMine && <Can permission="screentimefx.work"><Button icon={Plus} onClick={() => setDialog({})}>Déclarer du temps</Button></Can>}
        </div>
        {sheet.isLoading && <LoadingState />}
        {sheet.error && <ErrorState error={sheet.error} onRetry={sheet.refetch} />}
        {s && (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-sm">
              <thead>
                <tr className="border-b border-ink-100 text-xs uppercase tracking-wide text-ink-400 dark:border-ink-800">
                  <th className="py-2 text-left font-medium">Projet / tâche</th>
                  {s.days.map((d) => <th key={d} className="px-2 py-2 text-right font-medium">{dayLabel(d)}</th>)}
                  <th className="py-2 text-right font-medium">Total</th>
                </tr>
              </thead>
              <tbody>
                {s.rows.length === 0 && <tr><td colSpan={9} className="py-8 text-center text-ink-400">Aucun temps déclaré cette semaine.</td></tr>}
                {s.rows.map((r) => (
                  <tr key={`${r.project.id}-${r.task?.id ?? 'none'}`} className="border-b border-ink-50 dark:border-ink-900">
                    <td className="py-2">
                      <span className="flex items-center gap-2"><ProjectDot color={r.project.color} />{r.project.name}</span>
                      {r.task && <Link to={taskLink(r.task)} className="ml-4.5 text-xs text-ink-500 hover:underline">{r.task.title}</Link>}
                    </td>
                    {r.days.map((m, i) => <td key={s.days[i]} className="px-2 py-2 text-right tabular-nums">{m ? formatDuration(m) : <span className="text-ink-300">·</span>}</td>)}
                    <td className="py-2 text-right font-semibold tabular-nums">{formatDuration(r.total)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot>
                <tr className="font-semibold">
                  <td className="py-2">Total</td>
                  {s.totals.map((m, i) => <td key={s.days[i]} className="px-2 py-2 text-right tabular-nums">{m ? formatDuration(m) : '—'}</td>)}
                  <td className="py-2 text-right tabular-nums">{formatDuration(s.total)}</td>
                </tr>
              </tfoot>
            </table>
            <div className="mt-3 max-w-sm space-y-1 text-xs text-ink-500">
              <p>{formatDuration(s.total)} déclarées sur {formatDuration(s.capacity)} de référence (5 × {formatDuration(s.workday_minutes)}).</p>
              <LoadBar minutes={s.total} capacity={s.capacity} />
            </div>
          </div>
        )}
      </Card>
      {isMine && (
        <Card>
          <h2 className="mb-3 font-semibold">Mes saisies de la semaine</h2>
          {remove.error && <div className="mb-3"><Alert>{remove.error.userMessage}</Alert></div>}
          <DataTable rows={(entries.data?.results ?? []).filter((e) => !e.is_running)} columns={[
            { key: 'date', header: 'Date', render: (e) => formatDate(e.date) },
            { key: 'project', header: 'Projet', render: (e) => <span className="flex items-center gap-2"><ProjectDot color={e.project.color} />{e.project.name}</span> },
            { key: 'task', header: 'Tâche', className: 'hidden md:table-cell', render: (e) => e.task?.title ?? '—' },
            { key: 'note', header: 'Note', className: 'hidden lg:table-cell', render: (e) => e.note || '—' },
            { key: 'minutes', header: 'Durée', className: 'text-right', render: (e) => <span>{formatDuration(e.minutes)}{e.source === 'timer' && <Clock className="ml-1 inline size-3 text-ink-400" aria-label="minuteur" />}</span> },
            { key: 'actions', header: '', className: 'text-right', render: (e) => (
              <Can permission="screentimefx.work">
                <span className="inline-flex gap-1">
                  <Button size="sm" variant="ghost" icon={Pencil} aria-label="Modifier" onClick={() => setDialog({ entry: e })} />
                  <Button size="sm" variant="ghost" icon={Trash2} aria-label="Supprimer" onClick={() => remove.mutate(e.id)} />
                </span>
              </Can>
            ) },
          ]} empty={<p className="py-4 text-center text-sm text-ink-400">Aucune saisie.</p>} />
        </Card>
      )}
      {dialog && <TimeEntryModal entry={dialog.entry} onClose={() => setDialog(null)} />}
    </div>
  )
}

/* ================================================================== Rapports */
export function ReportsPage() {
  const api = useApi()
  const { orgId, can } = useOrganization()
  const members = useMembers()
  const projects = useActiveProjects()
  const [period, setPeriod] = useState({ from: '', to: '' })
  const [groupBy, setGroupBy] = useState('member')
  const [userId, setUserId] = useState('')
  const [projectId, setProjectId] = useState('')
  const query = { from: period.from || undefined, to: period.to || undefined, user: userId || undefined, project: projectId || undefined }
  const report = useQuery({ queryKey: stxKey(orgId, 'report', groupBy, query), queryFn: () => api.stxTimeReport(orgId, { ...query, group_by: groupBy }), placeholderData: (p) => p })
  const exportCsv = useMutation({ mutationFn: () => api.stxExportTime(orgId, query), onSuccess: ({ blob, filename }) => saveBlob(blob, filename) })
  const r = report.data
  const max = Math.max(1, ...(r?.rows ?? []).map((x) => x.minutes))
  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-end gap-3">
        <div className="w-40"><Input label="Du" type="date" value={period.from} onChange={(e) => setPeriod((p) => ({ ...p, from: e.target.value }))} /></div>
        <div className="w-40"><Input label="Au" type="date" value={period.to} onChange={(e) => setPeriod((p) => ({ ...p, to: e.target.value }))} /></div>
        <div className="w-44">
          <Select label="Regrouper par" value={groupBy} onChange={(e) => setGroupBy(e.target.value)}
            options={[{ value: 'member', label: 'Collaborateur' }, { value: 'project', label: 'Projet' }, { value: 'task', label: 'Tâche' }]} />
        </div>
        {can('screentimefx.view_all') && (
          <div className="w-48">
            <Select label="Collaborateur" value={userId} onChange={(e) => setUserId(e.target.value)}
              options={[{ value: '', label: 'Tous' }, ...(members.data ?? []).map((m) => ({ value: m.id, label: userName(m) }))]} />
          </div>
        )}
        <div className="w-48">
          <Select label="Projet" value={projectId} onChange={(e) => setProjectId(e.target.value)}
            options={[{ value: '', label: 'Tous' }, ...(projects.data?.results ?? []).map((p) => ({ value: p.id, label: p.name }))]} />
        </div>
        <Can permission="screentimefx.export"><Button variant="secondary" icon={Download} loading={exportCsv.isPending} onClick={() => exportCsv.mutate()}>Exporter (CSV)</Button></Can>
      </div>
      {exportCsv.error && <div className="mb-3"><Alert>{exportCsv.error.userMessage}</Alert></div>}
      {report.isLoading && <LoadingState />}
      {report.error && <ErrorState error={report.error} onRetry={report.refetch} />}
      {r && (
        <div className="space-y-3">
          <p className="text-sm text-ink-500">
            Du {formatDate(r.date_from)} au {formatDate(r.date_to)} · {r.scope === 'team' ? 'toute l’équipe' : 'mes temps uniquement'} · total <strong>{formatDuration(r.total_minutes)}</strong>
          </p>
          {r.rows.length === 0 && <EmptyState icon={Clock} title="Aucun temps sur la période" />}
          <ul className="space-y-3 text-sm">
            {r.rows.map((row) => (
              <li key={row.key ?? 'none'}>
                <div className="mb-1 flex items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-2">
                    {row.color && <ProjectDot color={row.color} />}
                    <span className="truncate">{row.label}</span>
                    {row.project && <span className="truncate text-xs text-ink-400">{row.project}</span>}
                  </span>
                  <span className="shrink-0 font-semibold">
                    {formatDuration(row.minutes)}
                    {row.estimate_minutes ? <span className="font-normal text-ink-500"> / {formatDuration(row.estimate_minutes)} estimées</span> : null}
                  </span>
                </div>
                <LoadBar minutes={row.minutes} capacity={row.estimate_minutes || max} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  )
}

/* ================================================================== Paramètres */
export function ScreenTimeFXSettingsPage() {
  const api = useApi()
  const { orgId } = useOrganization()
  const settings = useQuery({ queryKey: stxKey(orgId, 'settings'), queryFn: () => api.stxSettings(orgId) })
  return (
    <Can permission="screentimefx.manage" fallback={<EmptyState title="Accès restreint" />}>
      {settings.isLoading && <LoadingState />}
      {settings.error && <ErrorState error={settings.error} onRetry={settings.refetch} />}
      {settings.data && <SettingsForm initial={settings.data} />}
    </Can>
  )
}

function SettingsForm({ initial }) {
  const api = useApi()
  const { orgId } = useOrganization()
  const invalidate = useInvalidateStx()
  const [workday, setWorkday] = useState(formatDuration(initial.workday_minutes).replace(/\s/g, ''))
  const [lockDays, setLockDays] = useState(String(initial.time_lock_days))
  const workdayMinutes = parseDuration(workday)
  const save = useMutation({
    mutationFn: () => api.stxUpdateSettings(orgId, { workday_minutes: workdayMinutes, time_lock_days: Number(lockDays) }),
    onSuccess: invalidate,
  })
  const errors = save.error?.fieldErrors ?? {}
  return (
    <Card>
      <h2 className="mb-4 font-semibold">Paramètres</h2>
      <div className="grid gap-4 sm:grid-cols-2">
        <Input label="Journée de travail de référence" value={workday} onChange={(e) => setWorkday(e.target.value)}
          error={workday && (!workdayMinutes || workdayMinutes < 60) ? 'Entre 1 h et 24 h.' : errors.workday_minutes}
          hint="Sert uniquement au calcul de la charge (barres de capacité)." />
        <Input label="Verrouillage des temps (jours)" type="number" min="0" max="365" value={lockDays} onChange={(e) => setLockDays(e.target.value)}
          error={errors.time_lock_days} hint="Au-delà, un temps déclaré ne peut plus être ajouté, modifié ni supprimé. 0 = jamais." />
      </div>
      {save.error && !Object.keys(errors).length && <div className="mt-4"><Alert>{save.error.userMessage}</Alert></div>}
      {save.isSuccess && <div className="mt-4"><Alert tone="success">Paramètres enregistrés.</Alert></div>}
      <div className="mt-4 flex justify-end">
        <Button loading={save.isPending} disabled={!workdayMinutes || workdayMinutes < 60 || lockDays === ''} onClick={() => save.mutate()}>Enregistrer</Button>
      </div>
      <p className="mt-6 text-xs text-ink-400">
        ScreenTimeFX ne surveille pas les écrans : aucune capture, aucun relevé d’activité, d’applications ou de sites.
        Seul le temps déclaré par chaque collaborateur est enregistré, et lui seul peut le modifier.
      </p>
    </Card>
  )
}
