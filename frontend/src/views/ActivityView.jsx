import { useMemo, useState } from 'react'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { formatRelativeTime } from '../data/initialData'

export default function ActivityView() {
  const { state, openProjectTasks } = useOrbit()
  const [projectFilter, setProjectFilter] = useState('all')
  const [typeFilter, setTypeFilter] = useState('all')
  const [search, setSearch] = useState('')

  const memberMap = useMemo(
    () => Object.fromEntries(state.members.map((m) => [m.id, m])),
    [state.members],
  )
  const projectMap = useMemo(
    () => Object.fromEntries(state.projects.map((p) => [p.id, p])),
    [state.projects],
  )

  const filteredActivities = useMemo(() => {
    const q = search.trim().toLowerCase()
    return state.activities.filter((act) => {
      if (projectFilter !== 'all' && act.projectId !== projectFilter) return false
      if (typeFilter !== 'all' && act.type !== typeFilter) return false
      if (q) {
        const actor = memberMap[act.actorId]?.name || ''
        const proj = act.projectId ? projectMap[act.projectId]?.name || '' : ''
        const hay = `${actor} ${act.message} ${act.detail || ''} ${act.commentText || ''} ${proj}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [memberMap, projectFilter, projectMap, search, state.activities, typeFilter])

  const getVisual = (type) => {
    switch (type) {
      case 'complete':
        return { cls: 'complete-icon', icon: 'fa-regular fa-circle-check' }
      case 'comment':
        return { cls: 'comment-icon', icon: 'fa-regular fa-comment' }
      case 'create':
        return { cls: 'create-icon', icon: 'fa-regular fa-clipboard' }
      case 'member':
        return { cls: 'member-icon', icon: 'fa-solid fa-user-plus' }
      case 'update':
        return { cls: 'update-icon', icon: 'fa-regular fa-message' }
      default:
        return { cls: 'file-icon', icon: 'fa-regular fa-folder' }
    }
  }

  return (
    <div>
      <TopBar
        title="Activity"
        subtitle="Live feed of task moves, comments, new projects, and team updates."
      />

      <section className="toolbar-row">
        <div className="search-box">
          <i className="fa-solid fa-magnifying-glass"></i>
          <input
            type="text"
            placeholder="Search activity by member, task, or comment..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <select
          className="select-control"
          aria-label="Filter activities by project"
          value={projectFilter}
          onChange={(e) => setProjectFilter(e.target.value)}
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
          aria-label="Filter activities by event type"
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
        >
          <option value="all">All Events</option>
          <option value="status">Status Changes</option>
          <option value="complete">Completions</option>
          <option value="comment">Comments</option>
          <option value="create">Created Items</option>
          <option value="member">Team Changes</option>
        </select>
      </section>

      {filteredActivities.length === 0 ? (
        <div className="empty-box">
          <i className="fa-solid fa-clock-rotate-left"></i>
          <h4>
            {state.activities.length === 0
              ? 'No activity yet'
              : 'No activities match your filters'}
          </h4>
          <p>Try clearing a filter or move a task on the Kanban board to generate activity.</p>
          {(search.trim() !== '' || projectFilter !== 'all' || typeFilter !== 'all') && (
            <div className="empty-actions">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  setSearch('')
                  setProjectFilter('all')
                  setTypeFilter('all')
                }}
              >
                Clear Filters
              </button>
            </div>
          )}
        </div>
      ) : (
        <section className="activity-list">
          {filteredActivities.map((item) => {
            const actor = memberMap[item.actorId]
            const project = item.projectId ? projectMap[item.projectId] : null
            const vis = getVisual(item.type)

            return (
              <article key={item.id} className="activity-item">
                <div className={`activity-icon ${vis.cls}`}>
                  <i className={vis.icon}></i>
                </div>

                <div className="activity-content">
                  <div className="activity-main">
                    <div className="activity-description">
                      <h2>
                        <strong>{actor?.name || 'Team Member'}</strong> {item.message}
                      </h2>
                      {item.commentText && <p className="comment-quote">{item.commentText}</p>}
                      <p>
                        {project &&
                        item.detail?.trim().toLowerCase() === project.name.trim().toLowerCase() ? (
                          <button
                            type="button"
                            className="text-link-btn"
                            onClick={() => openProjectTasks(project.id)}
                          >
                            {project.name}
                          </button>
                        ) : (
                          <>
                            {item.detail}
                            {project && (
                              <>
                                {' • '}
                                <button
                                  type="button"
                                  className="text-link-btn"
                                  onClick={() => openProjectTasks(project.id)}
                                >
                                  {project.name}
                                </button>
                              </>
                            )}
                          </>
                        )}
                      </p>
                    </div>
                    <time dateTime={item.createdAt}>{formatRelativeTime(item.createdAt)}</time>
                  </div>
                </div>
              </article>
            )
          })}
        </section>
      )}
    </div>
  )
}
