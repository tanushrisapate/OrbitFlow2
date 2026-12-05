import { useEffect, useMemo, useState } from 'react'
import { orbitApi } from '../api/orbitApi'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { isTaskOverdue } from '../data/initialData'

export default function AnalyticsView() {
  const { state, apiMode } = useOrbit()
  const [period, setPeriod] = useState('month')
  const [projectId, setProjectId] = useState('all')
  const [hoveredIdx, setHoveredIdx] = useState(null)
  const [renderNow] = useState(() => Date.now())
  const [reloadKey, setReloadKey] = useState(0)
  const requestKey = `${apiMode}:${period}:${projectId}:${reloadKey}:${state.tasks.length}`
  const [fetchState, setFetchState] = useState({ key: '', summary: null, error: '' })

  useEffect(() => {
    if (apiMode !== 'api') return
    const controller = new AbortController()
    orbitApi
      .getAnalyticsSummary(
        {
          period,
          projectId: projectId === 'all' ? 'all' : projectId,
        },
        controller.signal,
      )
      .then((res) => {
        setFetchState({ key: requestKey, summary: res, error: '' })
      })
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          setFetchState({
            key: requestKey,
            summary: null,
            error: err?.message || 'Unable to load analytics summary.',
          })
        }
      })
    return () => controller.abort()
  }, [apiMode, period, projectId, requestKey])

  const apiSummary = apiMode === 'api' ? fetchState.summary : null
  const apiError = apiMode === 'api' ? fetchState.error : ''
  const loading = apiMode === 'api' && fetchState.key !== requestKey

  const scopedTasks = useMemo(() => {
    return state.tasks.filter((t) => {
      if (projectId !== 'all' && t.projectId !== projectId) return false
      if (period === 'week') {
        const ageDays = (renderNow - new Date(t.createdAt).getTime()) / 86400000
        return ageDays <= 7 || t.status !== 'done'
      }
      return true
    })
  }, [period, projectId, renderNow, state.tasks])

  const summary = useMemo(() => {
    const total = apiSummary ? apiSummary.total : scopedTasks.length
    const completed = apiSummary
      ? apiSummary.completed
      : scopedTasks.filter((t) => t.status === 'done').length
    const inProgress = apiSummary
      ? apiSummary.inProgress
      : scopedTasks.filter((t) => t.status === 'in_progress' || t.status === 'review').length
    const todo = apiSummary ? apiSummary.todo : scopedTasks.filter((t) => t.status === 'todo').length
    const pending = apiSummary ? apiSummary.pending : total - completed
    const overdue = apiSummary ? apiSummary.overdue : scopedTasks.filter(isTaskOverdue).length
    const rate = apiSummary
      ? apiSummary.completionRate
      : total > 0
        ? Math.round((completed / total) * 100)
        : 0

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
          : `conic-gradient(#28783a 0deg ${completedDeg}deg, #e9bd42 ${completedDeg}deg ${
              completedDeg + progressDeg
            }deg, #d9ddda ${completedDeg + progressDeg}deg 360deg)`,
    }
  }, [apiSummary, scopedTasks])

  const trendSeries = useMemo(() => {
    const labels = apiSummary?.trend?.length
      ? apiSummary.trend.map((p) => p.label)
      : period === 'week'
        ? ['Day 1', 'Day 2', 'Day 3', 'Day 4']
        : period === 'year'
          ? ['Q1', 'Q2', 'Q3', 'Q4']
          : ['Week 1', 'Week 2', 'Week 3', 'Week 4']

    const baseDone = summary.completed
    const weights = period === 'week' ? [0.2, 0.45, 0.7, 1] : [0.3, 0.55, 0.75, 1]
    const values = apiSummary?.trend?.length
      ? apiSummary.trend.map((p) => p.value)
      : weights.map((w, i) => Math.max(i === 0 ? 1 : 0, Math.round(baseDone * w)))
    const maxVal = Math.max(10, ...values)
    const xCoords = [35, 185, 335, 490]
    const points = values.map((val, idx) => {
      const y = Math.round(218 - (val / maxVal) * 190)
      return { x: xCoords[idx], y, val, label: labels[idx] }
    })

    const linePath = points.map((p, idx) => `${idx === 0 ? 'M' : 'L'}${p.x} ${p.y}`).join(' ')
    const areaPath = `${linePath} L${points[points.length - 1].x} 218 L${points[0].x} 218 Z`
    return { points, linePath, areaPath, maxVal }
  }, [apiSummary, period, summary.completed])

  const memberWorkload = useMemo(() => {
    return state.members
      .map((member) => {
        const assigned = scopedTasks.filter((t) => t.assigneeId === member.id)
        const done = assigned.filter((t) => t.status === 'done').length
        return {
          id: member.id,
          name: member.name,
          total: assigned.length,
          done,
          pct: assigned.length > 0 ? Math.round((done / assigned.length) * 100) : 0,
        }
      })
      .sort((a, b) => b.total - a.total)
  }, [scopedTasks, state.members])

  return (
    <div>
      <TopBar
        title="Analytics"
        subtitle="Track live performance, task distribution, and team productivity."
        rightSlot={
          <>
            <select
              className="select-control"
              aria-label="Filter analytics by project"
              value={projectId}
              onChange={(e) => setProjectId(e.target.value)}
            >
              <option value="all">All Projects</option>
              {state.projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
            <select
              className="select-control"
              aria-label="Select analytics period"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
            >
              <option value="month">This Month</option>
              <option value="week">This Week</option>
              <option value="year">This Year</option>
            </select>
          </>
        }
      />

      {apiError && (
        <div className="api-error-banner" role="alert">
          <div className="api-error-banner-text">
            <i className="fa-solid fa-circle-exclamation"></i>
            <span>{apiError}</span>
          </div>
          <button
            type="button"
            className="btn-secondary"
            style={{ padding: '5px 12px', fontSize: '0.8rem' }}
            onClick={() => setReloadKey((k) => k + 1)}
          >
            Retry
          </button>
        </div>
      )}

      {loading && !apiSummary ? (
        <section className="stats-grid-compact" aria-busy="true" aria-label="Loading analytics">
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
        </section>
      ) : (
        <section className="stats-grid-compact">
        <article className="stat-card-compact completed-card">
          <div className="stat-icon-sm">
            <i className="fa-regular fa-circle-check"></i>
          </div>
          <div>
            <p className="stat-label">Completed</p>
            <h2>{summary.completed}</h2>
            <span className="positive" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
              <i className="fa-solid fa-arrow-up"></i> {summary.rate}% of total
            </span>
          </div>
        </article>

        <article className="stat-card-compact pending-card">
          <div className="stat-icon-sm">
            <i className="fa-regular fa-clock"></i>
          </div>
          <div>
            <p className="stat-label">Pending</p>
            <h2>{summary.pending}</h2>
            <span style={{ fontSize: '0.78rem', color: '#9c7116', fontWeight: 600 }}>
              {summary.inProgress} in progress
            </span>
          </div>
        </article>

        <article className="stat-card-compact overdue-card">
          <div className="stat-icon-sm">
            <i className="fa-solid fa-triangle-exclamation"></i>
          </div>
          <div>
            <p className="stat-label">Overdue</p>
            <h2>{summary.overdue}</h2>
            <span className="negative" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
              {summary.overdue > 0 ? 'Action needed' : 'Zero overdue'}
            </span>
          </div>
        </article>

        <article className="stat-card-compact rate-card">
          <div className="stat-icon-sm">
            <i className="fa-solid fa-chart-line"></i>
          </div>
          <div>
            <p className="stat-label">Completion Rate</p>
            <h2>{summary.rate}%</h2>
            <span className="positive" style={{ fontSize: '0.78rem', fontWeight: 600 }}>
              {summary.total} total tasks
            </span>
          </div>
        </article>
        </section>
      )}

      <section className="charts-container">
        <article className="panel">
          <h3>Completion Trend</h3>
          <div className="line-chart-wrap">
            <div className="y-axis-labels">
              <span>{trendSeries.maxVal}</span>
              <span>{Math.round(trendSeries.maxVal / 2)}</span>
              <span>0</span>
            </div>

            <div className="chart-area">
              {hoveredIdx !== null && trendSeries.points[hoveredIdx] && (
                <div className="svg-tooltip">
                  {trendSeries.points[hoveredIdx].label}:{' '}
                  <strong>{trendSeries.points[hoveredIdx].val}</strong> completed
                </div>
              )}
              <svg className="trend-chart" viewBox="0 0 520 245" role="img" aria-label="Completion trend">
                <defs>
                  <linearGradient id="areaFillReact" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#70ad67" stopOpacity="0.35" />
                    <stop offset="100%" stopColor="#70ad67" stopOpacity="0.06" />
                  </linearGradient>
                </defs>

                <line x1="20" y1="28" x2="505" y2="28" className="grid-line" />
                <line x1="20" y1="90" x2="505" y2="90" className="grid-line" />
                <line x1="20" y1="154" x2="505" y2="154" className="grid-line" />
                <line x1="20" y1="218" x2="505" y2="218" className="grid-line" />

                <path d={trendSeries.areaPath} fill="url(#areaFillReact)" />
                <path d={trendSeries.linePath} className="trend-line" />

                {trendSeries.points.map((pt, idx) => (
                  <circle
                    key={pt.label}
                    cx={pt.x}
                    cy={pt.y}
                    r={hoveredIdx === idx ? 8 : 6}
                    className="chart-point"
                    onMouseEnter={() => setHoveredIdx(idx)}
                    onMouseLeave={() => setHoveredIdx(null)}
                  />
                ))}
              </svg>

              <div className="x-axis-labels">
                {trendSeries.points.map((pt) => (
                  <span key={pt.label}>{pt.label}</span>
                ))}
              </div>
            </div>
          </div>
        </article>

        <article className="panel">
          <h3>Tasks by Status</h3>
          <div className="progress-content">
            <div className="donut-chart" style={{ background: summary.donutBg }}>
              <div className="donut-inner">
                <h2>{summary.total}</h2>
                <span>Tasks</span>
              </div>
            </div>

            <div className="progress-legend">
              <div className="legend-item">
                <span className="dot green-dot"></span>
                <span>Completed</span>
                <strong>
                  {summary.completed} ({summary.total ? Math.round((summary.completed / summary.total) * 100) : 0}%)
                </strong>
              </div>
              <div className="legend-item">
                <span className="dot yellow-dot"></span>
                <span>In Progress &amp; Review</span>
                <strong>
                  {summary.inProgress} ({summary.total ? Math.round((summary.inProgress / summary.total) * 100) : 0}%)
                </strong>
              </div>
              <div className="legend-item">
                <span className="dot grey-dot"></span>
                <span>To Do</span>
                <strong>
                  {summary.todo} ({summary.total ? Math.round((summary.todo / summary.total) * 100) : 0}%)
                </strong>
              </div>
            </div>
          </div>
        </article>
      </section>

      <section className="panel">
        <div className="panel-heading">
          <h3>Member Workload &amp; Completion</h3>
          <span style={{ fontSize: '0.78rem', color: '#6b746d' }}>
            Done / Assigned tasks
          </span>
        </div>
        <div className="workload-list">
          {memberWorkload.map((row) => (
            <div key={row.id} className="workload-row">
              <span style={{ fontWeight: 500 }}>{row.name}</span>
              <div className="progress-track">
                <div className="progress-fill" style={{ width: `${row.pct}%` }}></div>
              </div>
              <strong style={{ textAlign: 'right' }}>
                {row.done}/{row.total}
              </strong>
            </div>
          ))}
        </div>
      </section>
    </div>
  )
}
