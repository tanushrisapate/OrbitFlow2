import { useMemo, useState } from 'react'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { formatRelativeTime, isTaskOverdue } from '../data/initialData'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

export default function DashboardView() {
  const { state, setActiveTab, openProjectTasks } = useOrbit()
  const [period, setPeriod] = useState('month')
  const [workspaceId, setWorkspaceId] = useState('all')
  const [renderNow] = useState(() => Date.now())

  const scopedProjects = useMemo(() => {
    if (workspaceId === 'all') return state.projects
    return state.projects.filter((p) => p.workspaceId === workspaceId)
  }, [state.projects, workspaceId])

  const scopedProjectIds = useMemo(
    () => new Set(scopedProjects.map((p) => p.id)),
    [scopedProjects],
  )

  const scopedTasks = useMemo(() => {
    return state.tasks.filter((t) => {
      if (workspaceId !== 'all' && !scopedProjectIds.has(t.projectId)) return false
      if (period === 'week') {
        const ageDays = (renderNow - new Date(t.createdAt).getTime()) / 86400000
        return ageDays <= 7 || t.status !== 'done'
      }
      return true
    })
  }, [period, renderNow, scopedProjectIds, state.tasks, workspaceId])

  const metrics = useMemo(() => {
    const total = scopedTasks.length
    const completed = scopedTasks.filter((t) => t.status === 'done').length
    const inProgress = scopedTasks.filter(
      (t) => t.status === 'in_progress' || t.status === 'review',
    ).length
    const todo = scopedTasks.filter((t) => t.status === 'todo').length
    const pending = total - completed
    const overdue = scopedTasks.filter(isTaskOverdue).length
    const rate = total > 0 ? Math.round((completed / total) * 100) : 0

    const completedDeg = total > 0 ? (completed / total) * 360 : 0
    const progressDeg = total > 0 ? (inProgress / total) * 360 : 0
    return {
      total,
      completed,
      inProgress,
      todo,
      pending,
      overdue,
      rate,
      donutBg:
        total === 0
          ? 'conic-gradient(#d9ddda 0deg 360deg)'
          : `conic-gradient(#286b35 0deg ${completedDeg}deg, #efb900 ${completedDeg}deg ${
              completedDeg + progressDeg
            }deg, #d9ddda ${completedDeg + progressDeg}deg 360deg)`,
    }
  }, [scopedTasks])

  const weeklyBars = useMemo(() => {
    const counts = [0, 0, 0, 0, 0, 0, 0]
    scopedTasks.forEach((task) => {
      if (task.status === 'done') {
        const d = new Date(task.completedAt || task.createdAt)
        const jsDay = Number.isNaN(d.getTime()) ? 0 : d.getDay()
        const monIdx = (jsDay + 6) % 7
        counts[monIdx] += 1
      }
    })
    const maxVal = Math.max(4, ...counts)
    return DAYS.map((day, idx) => ({
      day,
      count: counts[idx],
      pct: Math.round((counts[idx] / maxVal) * 100),
    }))
  }, [scopedTasks])

  const memberById = useMemo(
    () => Object.fromEntries(state.members.map((m) => [m.id, m])),
    [state.members],
  )
  const projectById = useMemo(
    () => Object.fromEntries(state.projects.map((p) => [p.id, p])),
    [state.projects],
  )
  const recentActivities = useMemo(() => {
    const list =
      workspaceId === 'all'
        ? state.activities
        : state.activities.filter((act) => {
            if (act.workspaceId) return act.workspaceId === workspaceId
            if (act.projectId) return projectById[act.projectId]?.workspaceId === workspaceId
            return false
          })
    return list.slice(0, 5)
  }, [projectById, state.activities, workspaceId])

  const getActivityVisual = (type) => {
    if (type === 'complete') return { cls: 'complete-icon', icon: 'fa-regular fa-circle-check' }
    if (type === 'comment') return { cls: 'comment-icon', icon: 'fa-regular fa-comment' }
    if (type === 'create') return { cls: 'create-icon', icon: 'fa-regular fa-clipboard' }
    if (type === 'member') return { cls: 'member-icon', icon: 'fa-solid fa-user-plus' }
    return { cls: 'file-icon', icon: 'fa-regular fa-folder' }
  }

  return (
    <div>
      <TopBar
        title="Dashboard"
        subtitle="Overview of your work across all workspaces and projects."
        rightSlot={
          <>
            <select
              className="select-control"
              aria-label="Filter dashboard by workspace"
              value={workspaceId}
              onChange={(e) => setWorkspaceId(e.target.value)}
            >
              <option value="all">All Workspaces</option>
              {state.workspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))}
            </select>
            <select
              className="select-control"
              aria-label="Select dashboard timeframe"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
            >
              <option value="month">This Month</option>
              <option value="week">This Week</option>
              <option value="all">All Time</option>
            </select>
          </>
        }
      />

      <section className="stats-container">
        <div className="stat-card total-card">
          <div className="stat-icon">
            <i className="fa-regular fa-clipboard"></i>
          </div>
          <div className="stat-info">
            <h4>Total Tasks</h4>
            <h2>{metrics.total}</h2>
            <p className="positive">
              <i className="fa-solid fa-layer-group"></i> {scopedProjects.length} projects
            </p>
            <small>in selected scope</small>
          </div>
        </div>

        <div className="stat-card completed-card">
          <div className="stat-icon">
            <i className="fa-regular fa-circle-check"></i>
          </div>
          <div className="stat-info">
            <h4>Completed</h4>
            <h2>{metrics.completed}</h2>
            <p className="positive">
              <i className="fa-solid fa-arrow-up"></i> {metrics.rate}%
            </p>
            <small>completion rate</small>
          </div>
        </div>

        <div className="stat-card pending-card">
          <div className="stat-icon">
            <i className="fa-regular fa-clock"></i>
          </div>
          <div className="stat-info">
            <h4>Pending</h4>
            <h2>{metrics.pending}</h2>
            <p className="positive" style={{ color: '#9c7116' }}>
              <i className="fa-solid fa-spinner"></i> {metrics.inProgress} active
            </p>
            <small>{metrics.todo} waiting in To Do</small>
          </div>
        </div>

        <div className="stat-card overdue-card">
          <div className="stat-icon">
            <i className="fa-solid fa-triangle-exclamation"></i>
          </div>
          <div className="stat-info">
            <h4>Overdue</h4>
            <h2>{metrics.overdue}</h2>
            <p className={metrics.overdue > 0 ? 'negative' : 'positive'}>
              {metrics.overdue > 0 ? 'Needs attention' : 'On track'}
            </p>
            <small>past due date</small>
          </div>
        </div>
      </section>

      <section className="charts-container">
        <div className="panel">
          <h3>Project Progress</h3>
          <div className="progress-content">
            <div className="donut-chart" style={{ background: metrics.donutBg }}>
              <div className="donut-inner">
                <h2>{metrics.rate}%</h2>
                <span>Completed</span>
              </div>
            </div>

            <div className="progress-legend">
              <div className="legend-item">
                <span className="dot green-dot"></span>
                <span>Completed</span>
                <strong>{metrics.completed}</strong>
              </div>
              <div className="legend-item">
                <span className="dot yellow-dot"></span>
                <span>In Progress &amp; Review</span>
                <strong>{metrics.inProgress}</strong>
              </div>
              <div className="legend-item">
                <span className="dot grey-dot"></span>
                <span>To Do</span>
                <strong>{metrics.todo}</strong>
              </div>
            </div>
          </div>
        </div>

        <div className="panel">
          <div className="panel-heading">
            <h3>Weekly Completion</h3>
            <span style={{ fontSize: '0.78rem', color: '#6b746d' }}>
              Tasks finished by day
            </span>
          </div>
          <div className="bar-chart">
            <div className="chart-y-labels">
              <span>Max</span>
              <span>Mid</span>
              <span>0</span>
            </div>

            <div className="chart-main">
              <div className="chart-grid">
                <span></span>
                <span></span>
                <span></span>
                <span></span>
                <span></span>
              </div>

              <div className="bars">
                {weeklyBars.map((bar) => (
                  <div key={bar.day} className="bar-column">
                    <div className="bar-track">
                      <div
                        className="bar"
                        style={{ height: `${Math.max(bar.pct, bar.count > 0 ? 12 : 4)}%` }}
                      >
                        <div className="bar-tooltip">
                          {bar.day}: {bar.count} done
                        </div>
                      </div>
                    </div>
                    <span>{bar.day}</span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="bottom-container">
        <div className="panel">
          <div className="panel-heading">
            <h3>Recent Activity</h3>
            <button
              type="button"
              className="text-link-btn"
              onClick={() => setActiveTab('activity')}
            >
              View All <i className="fa-solid fa-arrow-right"></i>
            </button>
          </div>

          {recentActivities.length === 0 ? (
            <div className="empty-box">
              <i className="fa-regular fa-clipboard"></i>
              <h4>No recent activity</h4>
              <p>Your team&apos;s latest updates will appear here.</p>
            </div>
          ) : (
            <div>
              {recentActivities.map((item) => {
                const actor = memberById[item.actorId]
                const project = item.projectId ? projectById[item.projectId] : null
                const vis = getActivityVisual(item.type)
                return (
                  <div key={item.id} className="mini-activity-row">
                    <div className={`mini-activity-icon ${vis.cls}`}>
                      <i className={vis.icon}></i>
                    </div>
                    <div className="mini-activity-text">
                      <strong>{actor?.name || 'Team Member'}</strong> {item.message}
                      <small>
                        {item.detail}
                        {project &&
                        item.detail?.trim().toLowerCase() !== project.name.trim().toLowerCase()
                          ? ` • ${project.name}`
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

        <div className="panel">
          <div className="panel-heading">
            <h3>Project Overview</h3>
            <button
              type="button"
              className="text-link-btn"
              onClick={() => setActiveTab('projects')}
            >
              View All <i className="fa-solid fa-arrow-right"></i>
            </button>
          </div>

          {scopedProjects.length === 0 ? (
            <div className="empty-box">
              <i className="fa-regular fa-folder-open"></i>
              <h4>
                {state.workspaces.length === 0
                  ? 'Create your first workspace'
                  : 'No projects in this scope'}
              </h4>
              <p>
                {state.workspaces.length === 0
                  ? 'Start by creating a workspace to organize projects, team members, and tasks.'
                  : 'Create a project or switch the workspace filter above.'}
              </p>
              <button
                type="button"
                className="btn-primary"
                onClick={() =>
                  setActiveTab(state.workspaces.length === 0 ? 'workspaces' : 'projects')
                }
              >
                <i
                  className={
                    state.workspaces.length === 0
                      ? 'fa-solid fa-table-cells-large'
                      : 'fa-regular fa-folder'
                  }
                ></i>{' '}
                {state.workspaces.length === 0 ? 'Go to Workspaces' : 'Go to Projects'}
              </button>
            </div>
          ) : (
            scopedProjects.slice(0, 5).map((project) => {
              const pTasks = state.tasks.filter((t) => t.projectId === project.id)
              const pDone = pTasks.filter((t) => t.status === 'done').length
              const pct = pTasks.length > 0 ? Math.round((pDone / pTasks.length) * 100) : 0
              return (
                <div
                  key={project.id}
                  className="project-row"
                  onClick={() => openProjectTasks(project.id)}
                  title="Open project tasks"
                >
                  <div className="project-icon">
                    <i className={project.symbol || 'fa-regular fa-folder'}></i>
                  </div>
                  <span className="project-name">{project.name}</span>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${pct}%` }}></div>
                  </div>
                  <strong>{pct}%</strong>
                </div>
              )
            })
          )}
        </div>
      </section>
    </div>
  )
}
