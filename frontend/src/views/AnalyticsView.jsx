import { useEffect, useMemo, useState } from 'react'
import { orbitApi } from '../api/orbitApi'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { AVATAR_PALETTES, getOffsetIsoDate } from '../data/initialData'

const STATUS_COLORS = {
  todo: '#9aa59d',
  in_progress: '#d9a422',
  review: '#4c7cc2',
  done: '#28783a',
}

function formatDuration(hours) {
  if (hours === null || hours === undefined) return '—'
  if (hours < 1) return `${Math.max(1, Math.round(hours * 60))}m`
  if (hours < 48) return `${hours.toFixed(1)}h`
  return `${(hours / 24).toFixed(1)}d`
}

export default function AnalyticsView() {
  const { state, openProjectTasks } = useOrbit()
  const [period, setPeriod] = useState('month')
  const [projectId, setProjectId] = useState('all')
  const [startDate, setStartDate] = useState(() => getOffsetIsoDate(-14))
  const [endDate, setEndDate] = useState(() => getOffsetIsoDate(0))
  const [sortBy, setSortBy] = useState('highest_completion')
  const [hoveredTrendIdx, setHoveredTrendIdx] = useState(null)
  const [hoveredStatus, setHoveredStatus] = useState(null)
  const [reloadKey, setReloadKey] = useState(0)

  const activeProjectId =
    projectId !== 'all' && state.projects.some((p) => p.id === projectId) ? projectId : 'all'

  const referenceDate = getOffsetIsoDate(0)
  const customRangeInvalid = period === 'custom' && (!startDate || !endDate || startDate > endDate)
  const requestKey = `${period}:${activeProjectId}:${referenceDate}:${period === 'custom' ? `${startDate}:${endDate}` : ''}:${reloadKey}:${state.tasks.length}:${state.projects.length}`
  const perfRequestKey = `${requestKey}:${sortBy}`

  const [fetchState, setFetchState] = useState({
    key: '',
    summary: null,
    trend: null,
    distribution: null,
    memberWorkload: null,
    overdueAnalysis: null,
    error: '',
  })
  const [perfState, setPerfState] = useState({
    key: '',
    projectPerformance: null,
    error: '',
  })

  useEffect(() => {
    if (customRangeInvalid) return undefined
    const controller = new AbortController()
    const baseParams = {
      period,
      projectId: activeProjectId === 'all' ? undefined : activeProjectId,
      referenceDate,
      ...(period === 'custom' ? { startDate, endDate } : {}),
    }

    Promise.all([
      orbitApi.getAnalyticsSummary(baseParams, controller.signal),
      orbitApi.getAnalyticsCompletionTrend(baseParams, controller.signal),
      orbitApi.getAnalyticsTaskDistribution(baseParams, controller.signal),
      orbitApi.getAnalyticsMemberWorkload(baseParams, controller.signal),
      orbitApi.getAnalyticsOverdueAnalysis(baseParams, controller.signal),
    ])
      .then(
        ([
          summary,
          trend,
          distribution,
          memberWorkload,
          overdueAnalysis,
        ]) => {
          setFetchState({
            key: requestKey,
            summary,
            trend,
            distribution,
            memberWorkload,
            overdueAnalysis,
            error: '',
          })
        },
      )
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          setFetchState((prev) => ({
            ...prev,
            key: requestKey,
            error: err?.message || 'Unable to load analytics data.',
          }))
        }
      })

    return () => controller.abort()
  }, [activeProjectId, customRangeInvalid, endDate, period, referenceDate, requestKey, startDate])

  useEffect(() => {
    if (customRangeInvalid) return undefined
    const controller = new AbortController()
    const baseParams = {
      period,
      projectId: activeProjectId === 'all' ? undefined : activeProjectId,
      referenceDate,
      ...(period === 'custom' ? { startDate, endDate } : {}),
    }

    orbitApi
      .getAnalyticsProjectPerformance({ ...baseParams, sortBy }, controller.signal)
      .then((projectPerformance) => {
        setPerfState({
          key: perfRequestKey,
          projectPerformance,
          error: '',
        })
      })
      .catch((err) => {
        if (err?.name !== 'AbortError') {
          setPerfState((prev) => ({
            ...prev,
            key: perfRequestKey,
            error: err?.message || 'Unable to load project performance.',
          }))
        }
      })

    return () => controller.abort()
  }, [activeProjectId, customRangeInvalid, endDate, perfRequestKey, period, referenceDate, sortBy, startDate])

  const loading = !customRangeInvalid && fetchState.key !== requestKey
  const perfLoading = !customRangeInvalid && perfState.key !== perfRequestKey
  const summary = fetchState.summary
  const trendData = fetchState.trend
  const distribution = fetchState.distribution
  const projectRows = perfState.projectPerformance?.items || []
  const workloadRows = fetchState.memberWorkload?.items || []
  const overdueData = fetchState.overdueAnalysis
  const apiError = customRangeInvalid
    ? 'Start date cannot be after end date.'
    : fetchState.error || perfState.error

  const chartSeries = useMemo(() => {
    const rawPoints = trendData?.points || []
    if (rawPoints.length === 0) {
      return { points: [], linePath: '', areaPath: '', maxVal: 4, tickEvery: 1 }
    }
    const maxVal = Math.max(4, ...rawPoints.map((p) => p.value))
    const leftX = 36
    const rightX = 564
    const bottomY = 198
    const topY = 24
    const step = rawPoints.length > 1 ? (rightX - leftX) / (rawPoints.length - 1) : 0

    const points = rawPoints.map((pt, idx) => {
      const x = Math.round(rawPoints.length === 1 ? (leftX + rightX) / 2 : leftX + idx * step)
      const y = Math.round(bottomY - (pt.value / maxVal) * (bottomY - topY))
      return { x, y, val: pt.value, label: pt.label }
    })

    const linePath = points.map((p, idx) => `${idx === 0 ? 'M' : 'L'}${p.x} ${p.y}`).join(' ')
    const areaPath = `${linePath} L${points[points.length - 1].x} ${bottomY} L${points[0].x} ${bottomY} Z`
    const tickEvery =
      points.length <= 8 ? 1 : points.length <= 16 ? 2 : Math.ceil(points.length / 6)

    return { points, linePath, areaPath, maxVal, tickEvery }
  }, [trendData])

  const statusItems = distribution?.statuses || []

  return (
    <div className="analytics-page">
      <TopBar
        title="Analytics"
        subtitle="Understand project progress, team productivity, and overall performance."
        rightSlot={
          <div className="analytics-filters-bar">
            <select
              className="select-control"
              aria-label="Filter analytics by project"
              value={activeProjectId}
              onChange={(e) => setProjectId(e.target.value)}
            >
              <option value="all">All Accessible Projects</option>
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
              <option value="week">This Week</option>
              <option value="month">This Month</option>
              <option value="year">This Year</option>
              <option value="custom">Custom Date Range</option>
            </select>

            {period === 'custom' && (
              <div className="custom-date-range">
                <input
                  type="date"
                  className="select-control"
                  aria-label="Start date"
                  value={startDate}
                  onChange={(e) => setStartDate(e.target.value)}
                />
                <span className="date-range-sep">to</span>
                <input
                  type="date"
                  className="select-control"
                  aria-label="End date"
                  value={endDate}
                  onChange={(e) => setEndDate(e.target.value)}
                />
              </div>
            )}
          </div>
        }
      />

      {apiError && (
        <div className="api-error-banner" role="alert">
          <div className="api-error-banner-text">
            <i className="fa-solid fa-circle-exclamation"></i>
            <span>{apiError}</span>
          </div>
          {!customRangeInvalid && (
            <button
              type="button"
              className="btn-secondary btn-sm"
              onClick={() => setReloadKey((k) => k + 1)}
            >
              Retry
            </button>
          )}
        </div>
      )}

      {loading && !summary ? (
        <section className="stats-grid-compact" aria-busy="true" aria-label="Loading analytics">
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
        </section>
      ) : (
        <section className="stats-grid-compact" aria-label="Performance summary">
          <article className="stat-card-compact rate-card">
            <div className="stat-icon-sm">
              <i className="fa-solid fa-chart-line" aria-hidden="true"></i>
            </div>
            <div>
              <p className="stat-label">Completion Rate</p>
              <h2>{summary?.completionRate ?? 0}%</h2>
              <span className="stat-sub">
                {summary?.completed ?? 0} of {summary?.total ?? 0} tasks done
              </span>
            </div>
          </article>

          <article className="stat-card-compact completed-card">
            <div className="stat-icon-sm">
              <i className="fa-regular fa-circle-check" aria-hidden="true"></i>
            </div>
            <div>
              <p className="stat-label">Tasks Completed</p>
              <h2>{summary?.tasksCompleted ?? 0}</h2>
              <span className="stat-sub">finished in selected period</span>
            </div>
          </article>

          <article className="stat-card-compact pending-card">
            <div className="stat-icon-sm">
              <i className="fa-regular fa-hourglass-half" aria-hidden="true"></i>
            </div>
            <div>
              <p className="stat-label">Avg Completion Time</p>
              <h2>{formatDuration(summary?.avgCompletionHours)}</h2>
              <span className="stat-sub">
                {summary?.avgCompletionSampleSize
                  ? `across ${summary.avgCompletionSampleSize} completed task${
                      summary.avgCompletionSampleSize === 1 ? '' : 's'
                    }`
                  : 'No completed timestamps yet'}
              </span>
            </div>
          </article>

          <article className="stat-card-compact overdue-card">
            <div className="stat-icon-sm">
              <i className="fa-solid fa-triangle-exclamation" aria-hidden="true"></i>
            </div>
            <div>
              <p className="stat-label">Overdue Rate</p>
              <h2>{summary?.overdueRate ?? 0}%</h2>
              <span className="stat-sub">
                {summary?.overdue ?? 0} overdue of {summary?.tasksWithDueDate ?? 0} scheduled (current)
              </span>
            </div>
          </article>
        </section>
      )}

      <section className="charts-container">
        <article className="panel">
          <div className="panel-heading">
            <div>
              <h3>Completion Trend</h3>
              <p className="panel-subtitle">
                Completed with recorded timestamps in period ({trendData?.grouping || 'daily'} grouping)
                {trendData?.missingCompletedAtCount > 0
                  ? ` • ${trendData.missingCompletedAtCount} legacy task${
                      trendData.missingCompletedAtCount === 1 ? '' : 's'
                    } without timestamp excluded`
                  : ''}
              </p>
            </div>
            <span className="panel-badge">{trendData?.totalCompleted ?? 0} completed</span>
          </div>

          {loading && !trendData ? (
            <div className="skeleton-panel" style={{ height: 220 }} />
          ) : chartSeries.points.length === 0 ? (
            <div className="empty-box compact-empty">
              <i className="fa-solid fa-chart-line"></i>
              <h4>No data in selected date range</h4>
              <p>Try widening the reporting window or selecting another project.</p>
            </div>
          ) : (
            <div className="line-chart-wrap analytics-chart-wrap">
              <div className="y-axis-labels">
                <span>{chartSeries.maxVal}</span>
                <span>{Math.round(chartSeries.maxVal / 2)}</span>
                <span>0</span>
              </div>
              <div className="chart-area">
                {hoveredTrendIdx !== null && chartSeries.points[hoveredTrendIdx] && (
                  <div className="svg-tooltip" role="status">
                    {chartSeries.points[hoveredTrendIdx].label}:{' '}
                    <strong>{chartSeries.points[hoveredTrendIdx].val}</strong> completed
                  </div>
                )}
                <svg
                  className="trend-chart"
                  viewBox="0 0 580 220"
                  role="img"
                  aria-label="Completion trend chart"
                >
                  <defs>
                    <linearGradient id="analyticsAreaGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="#28783a" stopOpacity="0.28" />
                      <stop offset="100%" stopColor="#28783a" stopOpacity="0.03" />
                    </linearGradient>
                  </defs>
                  <line x1="24" y1="24" x2="568" y2="24" className="grid-line" />
                  <line x1="24" y1="82" x2="568" y2="82" className="grid-line" />
                  <line x1="24" y1="140" x2="568" y2="140" className="grid-line" />
                  <line x1="24" y1="198" x2="568" y2="198" className="grid-line" />
                  <path d={chartSeries.areaPath} fill="url(#analyticsAreaGrad)" />
                  <path d={chartSeries.linePath} className="trend-line" style={{ strokeWidth: 3 }} />
                  {chartSeries.points.map((pt, idx) => (
                    <circle
                      key={`${pt.label}-${idx}`}
                      cx={pt.x}
                      cy={pt.y}
                      r={hoveredTrendIdx === idx ? 6 : chartSeries.points.length > 16 ? 3.5 : 5}
                      className="chart-point"
                      tabIndex={0}
                      aria-label={`${pt.label}: ${pt.val} completed`}
                      onMouseEnter={() => setHoveredTrendIdx(idx)}
                      onMouseLeave={() => setHoveredTrendIdx(null)}
                      onFocus={() => setHoveredTrendIdx(idx)}
                      onBlur={() => setHoveredTrendIdx(null)}
                    />
                  ))}
                </svg>
                <div className="x-axis-labels">
                  {chartSeries.points.map((pt, idx) =>
                    idx % chartSeries.tickEvery === 0 || idx === chartSeries.points.length - 1 ? (
                      <span key={`${pt.label}-${idx}`}>{pt.label}</span>
                    ) : null,
                  )}
                </div>
              </div>
            </div>
          )}
        </article>

        <article className="panel">
          <div className="panel-heading">
            <div>
              <h3>Task Distribution</h3>
              <p className="panel-subtitle">Tasks broken down by workflow status</p>
            </div>
            <span className="panel-badge">{distribution?.total ?? 0} total</span>
          </div>

          {loading && !distribution ? (
            <div className="skeleton-panel" style={{ height: 220 }} />
          ) : (distribution?.total ?? 0) === 0 ? (
            <div className="empty-box compact-empty">
              <i className="fa-regular fa-chart-bar"></i>
              <h4>No tasks in scope</h4>
              <p>Add tasks to your projects to inspect workflow status distribution.</p>
            </div>
          ) : (
            <div className="status-dist-wrap">
              <div className="stacked-dist-bar" role="img" aria-label="Task status distribution bar">
                {statusItems.map((item) =>
                  item.count > 0 ? (
                    <div
                      key={item.status}
                      className="stacked-dist-seg"
                      style={{
                        width: `${Math.max(4, item.percentage)}%`,
                        background: STATUS_COLORS[item.status] || '#9aa59d',
                      }}
                      title={`${item.label}: ${item.count} (${item.percentage}%)`}
                      onMouseEnter={() => setHoveredStatus(item)}
                      onMouseLeave={() => setHoveredStatus(null)}
                    />
                  ) : null,
                )}
              </div>
              <div className="dist-hover-caption">
                {hoveredStatus
                  ? `${hoveredStatus.label}: ${hoveredStatus.count} tasks (${hoveredStatus.percentage}%)`
                  : 'Hover a segment or row for details'}
              </div>
              <div className="dist-rows">
                {statusItems.map((item) => (
                  <div
                    key={item.status}
                    className="dist-row"
                    onMouseEnter={() => setHoveredStatus(item)}
                    onMouseLeave={() => setHoveredStatus(null)}
                  >
                    <div className="dist-row-label">
                      <span
                        className="dot"
                        style={{ background: STATUS_COLORS[item.status] || '#9aa59d' }}
                      ></span>
                      <span>{item.label}</span>
                    </div>
                    <div className="progress-track">
                      <div
                        className="progress-fill"
                        style={{
                          width: `${item.percentage}%`,
                          background: STATUS_COLORS[item.status] || '#9aa59d',
                        }}
                      ></div>
                    </div>
                    <strong>
                      {item.count} ({item.percentage}%)
                    </strong>
                  </div>
                ))}
              </div>
            </div>
          )}
        </article>
      </section>

      <section className="panel analytics-table-panel">
        <div className="panel-heading panel-heading-wrap">
          <div>
            <h3>Project Performance</h3>
            <p className="panel-subtitle">Comparison across accessible projects</p>
          </div>
          <select
            className="select-control"
            aria-label="Sort project performance"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
          >
            <option value="highest_completion">Sort: Highest completion</option>
            <option value="lowest_completion">Sort: Lowest completion</option>
            <option value="most_tasks">Sort: Most tasks</option>
            <option value="most_overdue">Sort: Most overdue tasks</option>
          </select>
        </div>

        {perfLoading && !perfState.projectPerformance ? (
          <div className="dashboard-skeleton-stack" aria-busy="true">
            <div className="skeleton-line" style={{ width: '100%', height: 36 }} />
            <div className="skeleton-line" style={{ width: '100%', height: 36 }} />
          </div>
        ) : projectRows.length === 0 ? (
          <div className="empty-box compact-empty">
            <i className="fa-regular fa-folder-open"></i>
            <h4>No project performance data</h4>
            <p>You are not a member of any projects matching the selected filter.</p>
          </div>
        ) : (
          <div className="analytics-table-scroll">
            <table className="analytics-table">
              <thead>
                <tr>
                  <th>Project</th>
                  <th>Total</th>
                  <th>Completed</th>
                  <th>Pending</th>
                  <th>Overdue</th>
                  <th>Completion</th>
                </tr>
              </thead>
              <tbody>
                {projectRows.map((row) => (
                  <tr
                    key={row.projectId}
                    className="analytics-table-row-click"
                    onClick={() => openProjectTasks(row.projectId)}
                    title={`Open ${row.projectName} tasks`}
                  >
                    <td>
                      <strong>{row.projectName}</strong>
                      {row.workspaceName && (
                        <small className="table-subtext">{row.workspaceName}</small>
                      )}
                    </td>
                    <td>{row.totalTasks}</td>
                    <td>{row.completedTasks}</td>
                    <td>{row.pendingTasks}</td>
                    <td className={row.overdueTasks > 0 ? 'negative' : ''}>{row.overdueTasks}</td>
                    <td>
                      <div className="table-progress-cell">
                        <div className="progress-track">
                          <div
                            className="progress-fill"
                            style={{ width: `${row.completionPercentage}%` }}
                          ></div>
                        </div>
                        <span>{row.completionPercentage}%</span>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="bottom-container">
        <article className="panel">
          <div className="panel-heading">
            <div>
              <h3>Member Workload</h3>
              <p className="panel-subtitle">Actual members in selected accessible project(s)</p>
            </div>
            <span className="panel-badge">{workloadRows.length} members</span>
          </div>

          {loading && !fetchState.memberWorkload ? (
            <div className="dashboard-skeleton-stack" aria-busy="true">
              <div className="skeleton-line" style={{ width: '100%', height: 36 }} />
              <div className="skeleton-line" style={{ width: '100%', height: 36 }} />
            </div>
          ) : workloadRows.length === 0 ? (
            <div className="empty-box compact-empty">
              <i className="fa-solid fa-users"></i>
              <h4>No project member workload data</h4>
              <p>Select or create a project with assigned members to view workload.</p>
            </div>
          ) : (
            <div className="analytics-table-scroll">
              <table className="analytics-table">
                <thead>
                  <tr>
                    <th>Member</th>
                    <th>Assigned</th>
                    <th>Done</th>
                    <th>Pending</th>
                    <th>Overdue</th>
                    <th>Completion</th>
                  </tr>
                </thead>
                <tbody>
                  {workloadRows.map((row) => {
                    const palette =
                      AVATAR_PALETTES[(row.paletteIndex || 0) % AVATAR_PALETTES.length]
                    return (
                      <tr key={row.memberId}>
                        <td>
                          <div className="table-member-cell">
                            <span
                              className="avatar-pill"
                              style={{ background: palette.bg, color: palette.color }}
                            >
                              {row.initials}
                            </span>
                            <strong>{row.name}</strong>
                          </div>
                        </td>
                        <td>{row.assignedTasks}</td>
                        <td>{row.completedTasks}</td>
                        <td>{row.pendingTasks}</td>
                        <td className={row.overdueTasks > 0 ? 'negative' : ''}>
                          {row.overdueTasks}
                        </td>
                        <td>{row.completionPercentage}%</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </article>

        <article className="panel">
          <div className="panel-heading">
            <div>
              <h3>Overdue Analysis</h3>
              <p className="panel-subtitle">Current open overdue backlog in selected project(s)</p>
            </div>
            <span className="panel-badge">{overdueData?.totalOverdue ?? 0} overdue</span>
          </div>

          {loading && !overdueData ? (
            <div className="dashboard-skeleton-stack" aria-busy="true">
              <div className="skeleton-line" style={{ width: '100%', height: 36 }} />
              <div className="skeleton-line" style={{ width: '100%', height: 36 }} />
            </div>
          ) : (overdueData?.totalOverdue ?? 0) === 0 ? (
            <div className="empty-box compact-empty">
              <i className="fa-regular fa-circle-check"></i>
              <h4>No overdue tasks in this scope</h4>
              <p>All scheduled tasks in the selected projects are on track or completed.</p>
            </div>
          ) : (
            <>
              <div className="overdue-bucket-grid">
                {(overdueData?.byDuration || []).map((b) => (
                  <div key={b.bucket} className="overdue-bucket-card">
                    <span>{b.label}</span>
                    <strong>{b.count}</strong>
                  </div>
                ))}
              </div>
              <div className="analytics-table-scroll">
                <table className="analytics-table">
                  <thead>
                    <tr>
                      <th>Project</th>
                      <th>1–3d</th>
                      <th>4–7d</th>
                      <th>&gt; 7d</th>
                      <th>Total</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(overdueData?.byProject || []).map((row) => (
                      <tr key={row.projectId}>
                        <td>
                          <strong>{row.projectName}</strong>
                        </td>
                        <td>{row.days1To3}</td>
                        <td>{row.days4To7}</td>
                        <td>{row.daysOver7}</td>
                        <td className="negative">
                          <strong>{row.totalOverdue}</strong>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </article>
      </section>
    </div>
  )
}
