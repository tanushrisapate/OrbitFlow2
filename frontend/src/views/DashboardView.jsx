import { useEffect, useMemo, useState } from 'react'
import { orbitApi } from '../api/orbitApi'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import {
  PRIORITIES,
  PROJECT_SYMBOLS,
  TASK_STATUSES,
  formatRelativeTime,
  formatShortDate,
  getOffsetIsoDate,
} from '../data/initialData'

const TASK_FILTER_TABS = [
  { id: 'all', label: 'All' },
  { id: 'today', label: 'Today' },
  { id: 'upcoming', label: 'Upcoming' },
  { id: 'overdue', label: 'Overdue' },
]

const STATUS_META = Object.fromEntries(TASK_STATUSES.map((s) => [s.id, s.label]))

function getGreetingPrefix() {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
}

function getActivityVisual(type) {
  if (type === 'complete') return { cls: 'complete-icon', icon: 'fa-regular fa-circle-check' }
  if (type === 'comment') return { cls: 'comment-icon', icon: 'fa-regular fa-comment' }
  if (type === 'create') return { cls: 'create-icon', icon: 'fa-regular fa-clipboard' }
  if (type === 'member') return { cls: 'member-icon', icon: 'fa-solid fa-user-plus' }
  return { cls: 'file-icon', icon: 'fa-regular fa-folder' }
}

export default function DashboardView() {
  const {
    state,
    currentUserMember,
    canCreateProjectInWorkspace,
    canCreateAnyProject,
    canEditTasksInProject,
    setActiveTab,
    openProjectTasks,
    openTasksWithFilter,
    addProject,
    addTask,
  } = useOrbit()

  const [workspaceId, setWorkspaceId] = useState('all')
  const [taskFilter, setTaskFilter] = useState('all')
  const [reloadKey, setReloadKey] = useState(0)

  const [fetchState, setFetchState] = useState({
    key: '',
    summary: null,
    myTasks: [],
    myProjects: [],
    recentActivity: [],
    error: '',
  })

  // Quick Create Project / Task modals
  const [quickModal, setQuickModal] = useState(null) // 'project' | 'task' | null
  const [projName, setProjName] = useState('')
  const [projDesc, setProjDesc] = useState('')
  const [projWsId, setProjWsId] = useState('')
  const [projDue, setProjDue] = useState(() => getOffsetIsoDate(14))
  const [projSymIdx, setProjSymIdx] = useState(0)
  const [projBusy, setProjBusy] = useState(false)
  const [projError, setProjError] = useState('')

  const [taskTitle, setTaskTitle] = useState('')
  const [taskProjId, setTaskProjId] = useState('')
  const [taskPriority, setTaskPriority] = useState('medium')
  const [taskDue, setTaskDue] = useState(() => getOffsetIsoDate(3))
  const [taskBusy, setTaskBusy] = useState(false)
  const [taskError, setTaskError] = useState('')

  const activeWorkspaceFilter = state.workspaces.some((w) => w.id === workspaceId)
    ? workspaceId
    : 'all'

  const creatableWorkspaces = useMemo(
    () => state.workspaces.filter((ws) => canCreateProjectInWorkspace(ws.id)),
    [canCreateProjectInWorkspace, state.workspaces],
  )
  const editableProjects = useMemo(
    () => state.projects.filter((p) => canEditTasksInProject(p.id)),
    [canEditTasksInProject, state.projects],
  )

  const referenceDate = getOffsetIsoDate(0)
  const requestKey = `${activeWorkspaceFilter}:${taskFilter}:${referenceDate}:${reloadKey}:${state.tasks.length}:${state.projects.length}:${state.workspaces.length}:${state.activities.length}`

  useEffect(() => {
    const controller = new AbortController()
    const wsParam = activeWorkspaceFilter === 'all' ? undefined : activeWorkspaceFilter

    Promise.all([
      orbitApi.getDashboardSummary(
        { workspaceId: wsParam, referenceDate },
        controller.signal,
      ),
      orbitApi.getDashboardMyTasks(
        { workspaceId: wsParam, filter: taskFilter, referenceDate, limit: 25 },
        controller.signal,
      ),
      orbitApi.getDashboardMyProjects(
        { workspaceId: wsParam, referenceDate },
        controller.signal,
      ),
      orbitApi.getDashboardRecentActivity(
        { workspaceId: wsParam, limit: 6 },
        controller.signal,
      ),
    ])
      .then(([summary, myTasks, myProjects, recentActivity]) => {
        setFetchState({
          key: requestKey,
          summary,
          myTasks: Array.isArray(myTasks) ? myTasks : [],
          myProjects: Array.isArray(myProjects) ? myProjects : [],
          recentActivity: Array.isArray(recentActivity) ? recentActivity : [],
          error: '',
        })
      })
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          setFetchState((prev) => ({
            ...prev,
            key: requestKey,
            error: err?.message || 'Unable to load dashboard workspace data.',
          }))
        }
      })

    return () => controller.abort()
  }, [activeWorkspaceFilter, referenceDate, requestKey, taskFilter])

  const loading = fetchState.key !== requestKey
  const summary = fetchState.summary
  const myTasks = fetchState.myTasks
  const myProjects = fetchState.myProjects
  const recentActivity = fetchState.recentActivity
  const apiError = fetchState.error

  const firstName = (currentUserMember?.name || 'there').trim()
  const greetingTitle = `${getGreetingPrefix()}, ${firstName}`

  const openQuickProjectModal = () => {
    const defaultWs =
      activeWorkspaceFilter !== 'all' && canCreateProjectInWorkspace(activeWorkspaceFilter)
        ? activeWorkspaceFilter
        : creatableWorkspaces[0]?.id || ''
    setProjName('')
    setProjDesc('')
    setProjWsId(defaultWs)
    setProjDue(getOffsetIsoDate(14))
    setProjSymIdx(0)
    setProjError('')
    setProjBusy(false)
    setQuickModal('project')
  }

  const openQuickTaskModal = () => {
    const defaultProj =
      (activeWorkspaceFilter !== 'all'
        ? editableProjects.find((p) => p.workspaceId === activeWorkspaceFilter)?.id
        : null) ||
      editableProjects[0]?.id ||
      ''
    setTaskTitle('')
    setTaskProjId(defaultProj)
    setTaskPriority('medium')
    setTaskDue(getOffsetIsoDate(3))
    setTaskError('')
    setTaskBusy(false)
    setQuickModal('task')
  }

  const handleQuickProjectSubmit = async (e) => {
    e.preventDefault()
    if (projBusy) return
    if (!projName.trim()) {
      setProjError('Project name is required.')
      return
    }
    if (!projWsId) {
      setProjError('Please select a workspace.')
      return
    }
    const chosen = PROJECT_SYMBOLS[projSymIdx] || PROJECT_SYMBOLS[0]
    setProjBusy(true)
    setProjError('')
    try {
      await addProject({
        name: projName.trim(),
        description: projDesc.trim(),
        workspaceId: projWsId,
        dueDate: projDue,
        symbol: chosen.symbol,
        variant: chosen.variant,
        memberIds: currentUserMember?.id ? [currentUserMember.id] : [],
      })
      setQuickModal(null)
      setReloadKey((k) => k + 1)
    } catch (err) {
      setProjError(err?.message || 'Unable to create project.')
    } finally {
      setProjBusy(false)
    }
  }

  const handleQuickTaskSubmit = async (e) => {
    e.preventDefault()
    if (taskBusy) return
    if (!taskTitle.trim()) {
      setTaskError('Task title is required.')
      return
    }
    if (!taskProjId) {
      setTaskError('Please select a project.')
      return
    }
    setTaskBusy(true)
    setTaskError('')
    try {
      await addTask({
        title: taskTitle.trim(),
        projectId: taskProjId,
        priority: taskPriority,
        dueDate: taskDue,
        assigneeId: currentUserMember?.id || null,
        status: 'todo',
      })
      setQuickModal(null)
      setReloadKey((k) => k + 1)
    } catch (err) {
      setTaskError(err?.message || 'Unable to create task.')
    } finally {
      setTaskBusy(false)
    }
  }

  const metricCards = [
    {
      id: 'all',
      label: 'My Tasks',
      value: summary?.myTasks ?? 0,
      hint: 'Assigned across projects',
      icon: 'fa-solid fa-list-check',
      toneClass: 'total-card',
      onClick: () => openTasksWithFilter({ assignee: 'me' }),
    },
    {
      id: 'today',
      label: 'Due Today',
      value: summary?.dueToday ?? 0,
      hint: 'Scheduled for today',
      icon: 'fa-regular fa-calendar-check',
      toneClass: 'completed-card',
      onClick: () => openTasksWithFilter({ assignee: 'me', due: 'today' }),
    },
    {
      id: 'overdue',
      label: 'Overdue',
      value: summary?.overdue ?? 0,
      hint: summary?.overdue > 0 ? 'Needs attention' : 'On track',
      icon: 'fa-solid fa-triangle-exclamation',
      toneClass: 'overdue-card',
      onClick: () => openTasksWithFilter({ assignee: 'me', due: 'overdue' }),
    },
    {
      id: 'upcoming',
      label: 'Upcoming',
      value: summary?.upcoming ?? 0,
      hint: 'Next 7 days',
      icon: 'fa-regular fa-clock',
      toneClass: 'pending-card',
      onClick: () => openTasksWithFilter({ assignee: 'me', due: 'upcoming' }),
    },
  ]

  return (
    <div className="dashboard-focus-page">
      <TopBar
        title={greetingTitle}
        subtitle="Your daily workspace. Everything you need to stay focused."
        rightSlot={
          <select
            className="select-control"
            aria-label="Filter dashboard by workspace"
            value={activeWorkspaceFilter}
            onChange={(e) => setWorkspaceId(e.target.value)}
          >
            <option value="all">All My Workspaces</option>
            {state.workspaces.map((ws) => (
              <option key={ws.id} value={ws.id}>
                {ws.name}
              </option>
            ))}
          </select>
        }
      />

      <section className="quick-actions-bar" aria-label="Quick actions">
        <div className="quick-actions-group">
          <button
            type="button"
            className="btn-primary btn-sm"
            disabled={!canCreateAnyProject}
            onClick={openQuickProjectModal}
            title={
              canCreateAnyProject
                ? 'Create a project in one of your workspaces'
                : 'Join or create a workspace first'
            }
          >
            <i className="fa-solid fa-folder-plus" aria-hidden="true"></i> Create Project
          </button>
          <button
            type="button"
            className="btn-secondary btn-sm"
            disabled={editableProjects.length === 0}
            onClick={openQuickTaskModal}
            title={
              editableProjects.length > 0
                ? 'Create a task assigned to you or your project'
                : 'Create or join a project first'
            }
          >
            <i className="fa-solid fa-plus" aria-hidden="true"></i> Create Task
          </button>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => setActiveTab('workspaces')}
          >
            <i className="fa-solid fa-table-cells-large" aria-hidden="true"></i> View Workspaces
          </button>
        </div>
        {summary && (
          <span className="quick-scope-meta">
            {summary.accessibleWorkspacesCount} workspace
            {summary.accessibleWorkspacesCount === 1 ? '' : 's'} • {summary.accessibleProjectsCount}{' '}
            project{summary.accessibleProjectsCount === 1 ? '' : 's'}
          </span>
        )}
      </section>

      {apiError && (
        <div className="api-error-banner" role="alert">
          <div className="api-error-banner-text">
            <i className="fa-solid fa-circle-exclamation"></i>
            <span>{apiError}</span>
          </div>
          <button
            type="button"
            className="btn-secondary btn-sm"
            onClick={() => setReloadKey((k) => k + 1)}
          >
            Retry
          </button>
        </div>
      )}

      {loading && !summary ? (
        <section className="stats-grid-compact" aria-busy="true" aria-label="Loading overview">
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
        </section>
      ) : (
        <section className="stats-grid-compact" aria-label="Personal productivity overview">
          {metricCards.map((card) => (
            <button
              key={card.id}
              type="button"
              className={`stat-card-compact stat-card-action ${card.toneClass}`}
              onClick={card.onClick}
            >
              <div className="stat-icon-sm">
                <i className={card.icon} aria-hidden="true"></i>
              </div>
              <div className="stat-card-body">
                <p className="stat-label">{card.label}</p>
                <h2>{card.value}</h2>
                <span className="stat-sub">{card.hint}</span>
              </div>
            </button>
          ))}
        </section>
      )}

      <section className="panel dashboard-tasks-panel" aria-label="My Tasks">
        <div className="panel-heading panel-heading-wrap">
          <div>
            <h3>My Tasks</h3>
            <p className="panel-subtitle">Tasks assigned to you across your projects</p>
          </div>
          <div className="segmented-tabs" role="tablist" aria-label="Filter my tasks">
            {TASK_FILTER_TABS.map((tab) => (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={taskFilter === tab.id}
                className={`segmented-tab ${taskFilter === tab.id ? 'active' : ''}`}
                onClick={() => setTaskFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {loading && !summary ? (
          <div className="dashboard-skeleton-stack" aria-busy="true">
            <div className="skeleton-line" style={{ width: '100%', height: 42 }} />
            <div className="skeleton-line" style={{ width: '100%', height: 42 }} />
            <div className="skeleton-line" style={{ width: '100%', height: 42 }} />
          </div>
        ) : myTasks.length === 0 ? (
          <div className="empty-box compact-empty">
            <i className="fa-regular fa-circle-check"></i>
            <h4>You&apos;re all caught up. No tasks need your attention right now.</h4>
            <p>
              {taskFilter === 'all'
                ? 'Tasks assigned to you in accessible projects will appear here.'
                : 'Try another filter tab or check your full task board.'}
            </p>
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => openTasksWithFilter({ assignee: 'me' })}
            >
              Open Task Board
            </button>
          </div>
        ) : (
          <div className="focus-task-list">
            {myTasks.map((task) => (
              <button
                key={task.id}
                type="button"
                className="focus-task-row"
                onClick={() =>
                  openTasksWithFilter({ projectId: task.projectId, taskId: task.id })
                }
              >
                <div className="focus-task-primary">
                  <span
                    className={`focus-status-dot status-${task.status}`}
                    aria-hidden="true"
                  ></span>
                  <div className="focus-task-titles">
                    <strong>{task.title}</strong>
                    <span className="focus-task-context">
                      {task.projectName}
                      {task.workspaceName ? ` • ${task.workspaceName}` : ''}
                    </span>
                  </div>
                </div>
                <div className="focus-task-meta">
                  <span className={`priority-badge priority-${task.priority}`}>
                    {task.priority}
                  </span>
                  <span className={`status-pill status-pill-${task.status}`}>
                    {STATUS_META[task.status] || task.status}
                  </span>
                  <span className={`due-chip ${task.isOverdue ? 'overdue' : ''}`}>
                    {task.dueDate ? formatShortDate(task.dueDate) : 'No due date'}
                  </span>
                </div>
              </button>
            ))}
          </div>
        )}
      </section>

      <section className="bottom-container">
        <div className="panel">
          <div className="panel-heading">
            <div>
              <h3>My Projects</h3>
              <p className="panel-subtitle">Projects where you hold project membership</p>
            </div>
            <button
              type="button"
              className="text-link-btn"
              onClick={() => setActiveTab('projects')}
            >
              All Projects <i className="fa-solid fa-arrow-right"></i>
            </button>
          </div>

          {loading && !summary ? (
            <div className="skeleton-line" style={{ width: '100%', height: 110 }} />
          ) : myProjects.length === 0 ? (
            <div className="empty-box compact-empty">
              <i className="fa-regular fa-folder-open"></i>
              <h4>
                {state.workspaces.length === 0
                  ? 'Create a workspace to get started'
                  : 'No projects yet'}
              </h4>
              <p>
                {state.workspaces.length === 0
                  ? 'Workspaces hold your team and projects.'
                  : 'Create your first project or ask a project Admin to add you.'}
              </p>
              {canCreateAnyProject ? (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  onClick={openQuickProjectModal}
                >
                  Create Project
                </button>
              ) : (
                <button
                  type="button"
                  className="btn-primary btn-sm"
                  onClick={() => setActiveTab('workspaces')}
                >
                  Go to Workspaces
                </button>
              )}
            </div>
          ) : (
            <div className="dashboard-project-grid">
              {myProjects.slice(0, 6).map((proj) => (
                <button
                  key={proj.id}
                  type="button"
                  className="dashboard-project-card"
                  onClick={() => openProjectTasks(proj.id)}
                >
                  <div className="dashboard-project-top">
                    <div className="project-icon">
                      <i className={proj.symbol || 'fa-regular fa-folder'} aria-hidden="true"></i>
                    </div>
                    <div className="dashboard-project-title">
                      <strong>{proj.name}</strong>
                      <span>{proj.workspaceName}</span>
                    </div>
                    <span className="project-pct-badge">{proj.completionPercentage}%</span>
                  </div>
                  {proj.description && (
                    <p className="dashboard-project-desc">{proj.description}</p>
                  )}
                  <div className="progress-track">
                    <div
                      className="progress-fill"
                      style={{ width: `${proj.completionPercentage}%` }}
                    ></div>
                  </div>
                  <div className="dashboard-project-stats">
                    <span>{proj.totalTasks} total tasks</span>
                    <span>{proj.myTasksCount} assigned to you</span>
                    {proj.nextDeadline && (
                      <span>Next: {formatShortDate(proj.nextDeadline)}</span>
                    )}
                  </div>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="panel">
          <div className="panel-heading">
            <div>
              <h3>Recent Activity</h3>
              <p className="panel-subtitle">Updates in your authorized projects</p>
            </div>
            <button
              type="button"
              className="text-link-btn"
              onClick={() => setActiveTab('activity')}
            >
              View All <i className="fa-solid fa-arrow-right"></i>
            </button>
          </div>

          {loading && !summary ? (
            <div className="skeleton-line" style={{ width: '100%', height: 110 }} />
          ) : recentActivity.length === 0 ? (
            <div className="empty-box compact-empty">
              <i className="fa-regular fa-bell"></i>
              <h4>No recent activity</h4>
              <p>Updates across your projects will show up here.</p>
            </div>
          ) : (
            <div className="compact-activity-list">
              {recentActivity.map((item) => {
                const vis = getActivityVisual(item.type)
                return (
                  <div key={item.id} className="mini-activity-row">
                    <div className={`mini-activity-icon ${vis.cls}`}>
                      <i className={vis.icon} aria-hidden="true"></i>
                    </div>
                    <div className="mini-activity-text">
                      <strong>{item.actorName}</strong> {item.message}
                      <small>
                        {item.detail}
                        {item.projectName &&
                        item.detail?.trim().toLowerCase() !==
                          item.projectName.trim().toLowerCase()
                          ? ` • ${item.projectName}`
                          : ''}
                      </small>
                    </div>
                    <span className="mini-activity-time">
                      {formatRelativeTime(item.createdAt)}
                    </span>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      </section>

      {quickModal === 'project' && (
        <Modal title="Create Project" onClose={() => setQuickModal(null)}>
          <form onSubmit={handleQuickProjectSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="dash-proj-name">Project Name</label>
              <input
                id="dash-proj-name"
                type="text"
                className="form-input"
                placeholder="e.g., Q4 Mobile Release"
                value={projName}
                onChange={(e) => setProjName(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="dash-proj-ws">Workspace</label>
              <select
                id="dash-proj-ws"
                className="form-select"
                value={projWsId}
                onChange={(e) => setProjWsId(e.target.value)}
              >
                {creatableWorkspaces.map((ws) => (
                  <option key={ws.id} value={ws.id}>
                    {ws.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label htmlFor="dash-proj-desc">Description</label>
              <textarea
                id="dash-proj-desc"
                rows={2}
                className="form-textarea"
                placeholder="Goals and deliverables..."
                value={projDesc}
                onChange={(e) => setProjDesc(e.target.value)}
              />
            </div>
            <div className="form-group">
              <label htmlFor="dash-proj-due">Target Due Date</label>
              <input
                id="dash-proj-due"
                type="date"
                className="form-input"
                value={projDue}
                onChange={(e) => setProjDue(e.target.value)}
              />
            </div>
            {projError && <p className="form-error">{projError}</p>}
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                disabled={projBusy}
                onClick={() => setQuickModal(null)}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={projBusy}>
                {projBusy ? 'Creating...' : 'Create Project'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {quickModal === 'task' && (
        <Modal title="Create Task" onClose={() => setQuickModal(null)}>
          <form onSubmit={handleQuickTaskSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="dash-task-title">Task Title</label>
              <input
                id="dash-task-title"
                type="text"
                className="form-input"
                placeholder="What needs to get done?"
                value={taskTitle}
                onChange={(e) => setTaskTitle(e.target.value)}
              />
            </div>
            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="dash-task-proj">Project</label>
                <select
                  id="dash-task-proj"
                  className="form-select"
                  value={taskProjId}
                  onChange={(e) => setTaskProjId(e.target.value)}
                >
                  {editableProjects.map((proj) => (
                    <option key={proj.id} value={proj.id}>
                      {proj.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="dash-task-priority">Priority</label>
                <select
                  id="dash-task-priority"
                  className="form-select"
                  value={taskPriority}
                  onChange={(e) => setTaskPriority(e.target.value)}
                >
                  {PRIORITIES.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="form-group">
              <label htmlFor="dash-task-due">Due Date</label>
              <input
                id="dash-task-due"
                type="date"
                className="form-input"
                value={taskDue}
                onChange={(e) => setTaskDue(e.target.value)}
              />
            </div>
            {taskError && <p className="form-error">{taskError}</p>}
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                disabled={taskBusy}
                onClick={() => setQuickModal(null)}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={taskBusy}>
                {taskBusy ? 'Creating...' : 'Add Task'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
