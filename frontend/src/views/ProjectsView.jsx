import { useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { AVATAR_PALETTES, PROJECT_SYMBOLS, formatShortDate } from '../data/initialData'

export default function ProjectsView() {
  const {
    state,
    selectedWorkspaceFilter,
    setSelectedWorkspaceFilter,
    openProjectTasks,
    addProject,
    updateProject,
    deleteProject,
  } = useOrbit()

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [sortBy, setSortBy] = useState('recent')
  const [openMenuId, setOpenMenuId] = useState(null)
  const [modalMode, setModalMode] = useState(null)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [workspaceId, setWorkspaceId] = useState(state.workspaces[0]?.id || '')
  const [dueDate, setDueDate] = useState('2026-12-25')
  const [symbolIdx, setSymbolIdx] = useState(0)
  const [memberIds, setMemberIds] = useState(['m-ts'])

  const workspaceMap = useMemo(
    () => Object.fromEntries(state.workspaces.map((w) => [w.id, w])),
    [state.workspaces],
  )
  const memberMap = useMemo(
    () => Object.fromEntries(state.members.map((m) => [m.id, m])),
    [state.members],
  )

  const enrichedProjects = useMemo(() => {
    return state.projects.map((p) => {
      const pTasks = state.tasks.filter((t) => t.projectId === p.id)
      const done = pTasks.filter((t) => t.status === 'done').length
      const progress = pTasks.length > 0 ? Math.round((done / pTasks.length) * 100) : 0
      const derivedStatus =
        pTasks.length > 0 && done === pTasks.length ? 'completed' : 'active'
      return {
        ...p,
        taskCount: pTasks.length,
        doneCount: done,
        progress,
        derivedStatus,
      }
    })
  }, [state.projects, state.tasks])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    const list = enrichedProjects.filter((p) => {
      if (selectedWorkspaceFilter !== 'all' && p.workspaceId !== selectedWorkspaceFilter) {
        return false
      }
      if (statusFilter !== 'all' && p.derivedStatus !== statusFilter) {
        return false
      }
      if (
        q &&
        !p.name.toLowerCase().includes(q) &&
        !(p.description || '').toLowerCase().includes(q)
      ) {
        return false
      }
      return true
    })

    return [...list].sort((a, b) => {
      if (sortBy === 'progress') return b.progress - a.progress
      if (sortBy === 'due') return (a.dueDate || '').localeCompare(b.dueDate || '')
      if (sortBy === 'name') return a.name.localeCompare(b.name)
      return new Date(b.createdAt).getTime() - new Date(a.createdAt).getTime()
    })
  }, [enrichedProjects, search, selectedWorkspaceFilter, sortBy, statusFilter])

  const openCreateModal = () => {
    setName('')
    setDescription('')
    setWorkspaceId(
      selectedWorkspaceFilter !== 'all'
        ? selectedWorkspaceFilter
        : state.workspaces[0]?.id || '',
    )
    setDueDate('2026-12-25')
    setSymbolIdx(0)
    setMemberIds(state.members.slice(0, 3).map((m) => m.id))
    setModalMode({ type: 'create' })
  }

  const openEditModal = (project) => {
    setName(project.name)
    setDescription(project.description || '')
    setWorkspaceId(project.workspaceId)
    setDueDate(project.dueDate || '2026-12-25')
    const foundIdx = PROJECT_SYMBOLS.findIndex((s) => s.symbol === project.symbol)
    setSymbolIdx(foundIdx >= 0 ? foundIdx : 0)
    setMemberIds(project.memberIds || [])
    setModalMode({ type: 'edit', project })
    setOpenMenuId(null)
  }

  const toggleMember = (id) => {
    setMemberIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!name.trim()) return
    const chosen = PROJECT_SYMBOLS[symbolIdx] || PROJECT_SYMBOLS[0]
    if (modalMode.type === 'create') {
      addProject({
        name,
        description,
        workspaceId,
        dueDate,
        symbol: chosen.symbol,
        variant: chosen.variant,
        memberIds,
      })
    } else if (modalMode.type === 'edit') {
      updateProject(modalMode.project.id, {
        name: name.trim(),
        description: description.trim(),
        workspaceId,
        dueDate,
        symbol: chosen.symbol,
        variant: chosen.variant,
        memberIds,
      })
    }
    setModalMode(null)
  }

  return (
    <div onClick={() => setOpenMenuId(null)}>
      <TopBar
        title="Projects"
        subtitle="Plan, track, and click any project to jump straight into its tasks."
        rightSlot={
          <button type="button" className="btn-primary" onClick={openCreateModal}>
            <i className="fa-solid fa-plus"></i>
            New Project
          </button>
        }
      />

      <section className="toolbar-row">
        <div className="search-box">
          <i className="fa-solid fa-magnifying-glass"></i>
          <input
            type="search"
            placeholder="Search projects..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <select
          className="select-control"
          aria-label="Filter by workspace"
          value={selectedWorkspaceFilter}
          onChange={(e) => setSelectedWorkspaceFilter(e.target.value)}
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
          aria-label="Filter by status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
        >
          <option value="all">Status: All</option>
          <option value="active">Status: Active</option>
          <option value="completed">Status: Completed</option>
        </select>

        <select
          className="select-control"
          aria-label="Sort projects"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value)}
        >
          <option value="recent">Sort: Recent</option>
          <option value="progress">Sort: Progress</option>
          <option value="due">Sort: Due Date</option>
          <option value="name">Sort: Name</option>
        </select>
      </section>

      {filtered.length === 0 ? (
        <div className="empty-box">
          <i className="fa-regular fa-folder-open"></i>
          <h4>No projects found</h4>
          <p>Adjust your workspace/status filters or start a new project.</p>
          <button type="button" className="btn-primary" onClick={openCreateModal}>
            <i className="fa-solid fa-plus"></i> New Project
          </button>
        </div>
      ) : (
        <div className="project-list">
          {filtered.map((project) => {
            const ws = workspaceMap[project.workspaceId]
            const members = (project.memberIds || []).map((id) => memberMap[id]).filter(Boolean)
            return (
              <article key={project.id} className="project-card">
                <div
                  className={`project-symbol ${
                    project.variant === 'yellow' ? 'yellow-symbol' : 'green-symbol'
                  }`}
                >
                  <i className={project.symbol || 'fa-regular fa-folder'}></i>
                </div>

                <div
                  className="project-details"
                  onClick={() => openProjectTasks(project.id)}
                  title="Open project tasks"
                >
                  <div className="project-title-row">
                    <h2>{project.name}</h2>
                    {ws && <span className="workspace-chip">{ws.name}</span>}
                  </div>
                  <p>{project.description}</p>
                  <div className="project-meta">
                    <span>
                      <i className="fa-regular fa-square-check"></i> {project.doneCount}/
                      {project.taskCount} tasks
                    </span>
                    <span>
                      <i className="fa-regular fa-calendar"></i> Due{' '}
                      {formatShortDate(project.dueDate)}
                    </span>
                  </div>
                </div>

                <div className="project-status">
                  <strong>{project.progress}%</strong>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${project.progress}%` }}></div>
                  </div>
                  <div className="member-avatars">
                    {members.slice(0, 3).map((m) => {
                      const pal = AVATAR_PALETTES[m.paletteIndex % AVATAR_PALETTES.length]
                      return (
                        <span
                          key={m.id}
                          className="avatar-pill"
                          style={{ background: pal.bg, color: pal.color }}
                          title={m.name}
                        >
                          {m.initials}
                        </span>
                      )
                    })}
                  </div>
                </div>

                <div
                  className="project-card-actions"
                  onClick={(e) => e.stopPropagation()}
                >
                  <button
                    type="button"
                    className="more-btn"
                    aria-label={`Project actions for ${project.name}`}
                    onClick={() =>
                      setOpenMenuId((prev) => (prev === project.id ? null : project.id))
                    }
                  >
                    <i className="fa-solid fa-ellipsis-vertical"></i>
                  </button>

                  {openMenuId === project.id && (
                    <div className="popover-menu compact">
                      <button
                        type="button"
                        className="popover-item"
                        onClick={() => openProjectTasks(project.id)}
                      >
                        <i className="fa-regular fa-square-check"></i>
                        <span>View Tasks</span>
                      </button>
                      <button
                        type="button"
                        className="popover-item"
                        onClick={() => openEditModal(project)}
                      >
                        <i className="fa-regular fa-pen-to-square"></i>
                        <span>Edit Project</span>
                      </button>
                      <button
                        type="button"
                        className="popover-item danger"
                        onClick={() => {
                          setOpenMenuId(null)
                          deleteProject(project.id)
                        }}
                      >
                        <i className="fa-regular fa-trash-can"></i>
                        <span>Delete Project</span>
                      </button>
                    </div>
                  )}
                </div>
              </article>
            )
          })}
        </div>
      )}

      {modalMode && (
        <Modal
          title={modalMode.type === 'create' ? 'Create New Project' : 'Edit Project'}
          onClose={() => setModalMode(null)}
        >
          <form onSubmit={handleSubmit}>
            <div className="form-group">
              <label htmlFor="proj-name">Project Name</label>
              <input
                id="proj-name"
                className="form-input"
                type="text"
                required
                placeholder="e.g., Customer Portal v2"
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label htmlFor="proj-desc">Description</label>
              <textarea
                id="proj-desc"
                className="form-textarea"
                rows={2}
                placeholder="Goals and deliverables..."
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>

            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="proj-ws">Workspace</label>
                <select
                  id="proj-ws"
                  className="form-select"
                  value={workspaceId}
                  onChange={(e) => setWorkspaceId(e.target.value)}
                >
                  {state.workspaces.map((ws) => (
                    <option key={ws.id} value={ws.id}>
                      {ws.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="proj-due">Target Due Date</label>
                <input
                  id="proj-due"
                  className="form-input"
                  type="date"
                  value={dueDate}
                  onChange={(e) => setDueDate(e.target.value)}
                />
              </div>
            </div>

            <div className="form-group">
              <label>Project Icon</label>
              <div className="chip-picker">
                {PROJECT_SYMBOLS.map((item, idx) => (
                  <button
                    key={item.symbol}
                    type="button"
                    className={`picker-chip ${symbolIdx === idx ? 'selected' : ''}`}
                    onClick={() => setSymbolIdx(idx)}
                  >
                    <i className={item.symbol}></i>
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="form-group">
              <label>Team Members</label>
              <div className="chip-picker">
                {state.members.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`picker-chip ${memberIds.includes(m.id) ? 'selected' : ''}`}
                    onClick={() => toggleMember(m.id)}
                  >
                    <span>{m.name}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="modal-footer">
              <button type="button" className="btn-secondary" onClick={() => setModalMode(null)}>
                Cancel
              </button>
              <button type="submit" className="btn-primary">
                {modalMode.type === 'create' ? 'Create Project' : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
