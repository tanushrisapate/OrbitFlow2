import { useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import {
  AVATAR_PALETTES,
  PRIORITIES,
  TASK_STATUSES,
  formatRelativeTime,
  formatShortDate,
  getOffsetIsoDate,
  isTaskOverdue,
} from '../data/initialData'

export default function TasksView() {
  const {
    state,
    currentUserMember,
    getProjectRole,
    canEditTasksInProject,
    canDeleteTask,
    pushToast,
    setActiveTab,
    selectedProjectFilter,
    setSelectedProjectFilter,
    addTask,
    moveTask,
    updateTask,
    deleteTask,
    addTaskComment,
  } = useOrbit()

  const editableProjects = useMemo(
    () => state.projects.filter((p) => canEditTasksInProject(p.id)),
    [canEditTasksInProject, state.projects],
  )
  const selectedProjectRole =
    selectedProjectFilter !== 'all' ? getProjectRole(selectedProjectFilter) : null
  const canCreateInCurrentScope =
    selectedProjectFilter !== 'all'
      ? canEditTasksInProject(selectedProjectFilter)
      : editableProjects.length > 0

  const [searchParams, setSearchParams] = useSearchParams()
  const assigneeFilter = searchParams.get('assignee') || 'all'
  const dueFilter = searchParams.get('due') || 'all'
  const initialUrlTask = useMemo(() => {
    const tid = searchParams.get('taskId')
    return tid ? state.tasks.find((t) => t.id === tid) || null : null
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const [viewModeOverride, setViewModeOverride] = useState(null)
  const viewMode = viewModeOverride ?? (state.settings.defaultView || 'kanban')
  const setViewMode = (mode) => setViewModeOverride(mode)
  const [search, setSearch] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('all')
  const [draggedTaskId, setDraggedTaskId] = useState(null)
  const [dragOverCol, setDragOverCol] = useState(null)

  const [showNewModal, setShowNewModal] = useState(false)
  const [detailTaskId, setDetailTaskId] = useState(() => initialUrlTask?.id || null)
  const [confirmDeleteTask, setConfirmDeleteTask] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const [commentSubmitting, setCommentSubmitting] = useState(false)
  const [commentText, setCommentText] = useState('')
  const [commentError, setCommentError] = useState('')

  // New Task form state
  const [newTitle, setNewTitle] = useState('')
  const [newDescription, setNewDescription] = useState('')
  const [newProjectId, setNewProjectId] = useState(state.projects[0]?.id || '')
  const [newStatus, setNewStatus] = useState('todo')
  const [newPriority, setNewPriority] = useState('medium')
  const [newDueDate, setNewDueDate] = useState(() => getOffsetIsoDate(7))
  const [newAssigneeId, setNewAssigneeId] = useState(() => currentUserMember.id)
  const [newErrors, setNewErrors] = useState({})

  // Edit Task draft state
  const [editTitle, setEditTitle] = useState(() => initialUrlTask?.title || '')
  const [editDescription, setEditDescription] = useState(() => initialUrlTask?.description || '')
  const [editProjectId, setEditProjectId] = useState(
    () => initialUrlTask?.projectId || state.projects[0]?.id || '',
  )
  const [editStatus, setEditStatus] = useState(() => initialUrlTask?.status || 'todo')
  const [editPriority, setEditPriority] = useState(() => initialUrlTask?.priority || 'medium')
  const [editDueDate, setEditDueDate] = useState(() => initialUrlTask?.dueDate || '')
  const [editAssigneeId, setEditAssigneeId] = useState(
    () => initialUrlTask?.assigneeId || currentUserMember.id,
  )
  const [editErrors, setEditErrors] = useState({})

  const memberMap = useMemo(
    () => Object.fromEntries(state.members.map((m) => [m.id, m])),
    [state.members],
  )
  const projectMap = useMemo(
    () => Object.fromEntries(state.projects.map((p) => [p.id, p])),
    [state.projects],
  )
  const workspaceMap = useMemo(
    () => Object.fromEntries(state.workspaces.map((w) => [w.id, w])),
    [state.workspaces],
  )

  const getProjectMembers = (projectId) => {
    const projRoster = state.projectMembersByProjectId?.[projectId]
    if (projRoster && projRoster.length > 0) {
      return projRoster.map((entry) => ({
        id: entry.memberId,
        name: entry.name,
        email: entry.email,
        initials: entry.initials,
        paletteIndex: entry.paletteIndex,
      }))
    }
    const proj = projectMap[projectId]
    if (proj?.memberIds?.length) {
      return proj.memberIds.map((id) => memberMap[id]).filter(Boolean)
    }
    const ws = proj ? workspaceMap[proj.workspaceId] : null
    if (ws?.memberIds?.length) {
      return ws.memberIds.map((id) => memberMap[id]).filter(Boolean)
    }
    return []
  }

  const hasActiveFilters =
    search.trim() !== '' ||
    selectedProjectFilter !== 'all' ||
    priorityFilter !== 'all' ||
    assigneeFilter !== 'all' ||
    dueFilter !== 'all'

  const clearFilters = () => {
    setSearch('')
    setSelectedProjectFilter('all')
    setPriorityFilter('all')
    const next = new URLSearchParams(searchParams)
    next.delete('assignee')
    next.delete('due')
    next.delete('projectId')
    setSearchParams(next)
  }

  const filteredTasks = useMemo(() => {
    const q = search.trim().toLowerCase()
    const todayIso = getOffsetIsoDate(0)
    const weekEndIso = getOffsetIsoDate(7)
    return state.tasks.filter((t) => {
      if (selectedProjectFilter !== 'all' && t.projectId !== selectedProjectFilter) return false
      if (priorityFilter !== 'all' && t.priority !== priorityFilter) return false
      if (assigneeFilter === 'me' && t.assigneeId !== currentUserMember.id) return false
      if (dueFilter === 'today') {
        if (t.status === 'done' || t.dueDate !== todayIso) return false
      } else if (dueFilter === 'overdue') {
        if (!isTaskOverdue(t)) return false
      } else if (dueFilter === 'upcoming') {
        if (t.status === 'done' || !t.dueDate || t.dueDate <= todayIso || t.dueDate > weekEndIso) {
          return false
        }
      }
      if (q && !t.title.toLowerCase().includes(q) && !(t.description || '').toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [assigneeFilter, currentUserMember.id, dueFilter, priorityFilter, search, selectedProjectFilter, state.tasks])

  const detailTask = useMemo(
    () => state.tasks.find((t) => t.id === detailTaskId) || null,
    [detailTaskId, state.tasks],
  )

  const openNewTask = (status = 'todo') => {
    if (!canCreateInCurrentScope) {
      pushToast('Access denied: you do not have edit permissions in this project.', 'error')
      return
    }
    setNewTitle('')
    setNewDescription('')
    setNewProjectId(
      selectedProjectFilter !== 'all'
        ? selectedProjectFilter
        : editableProjects[0]?.id || '',
    )
    setNewStatus(status)
    setNewPriority('medium')
    setNewDueDate(getOffsetIsoDate(7))
    setNewAssigneeId(currentUserMember.id)
    setNewErrors({})
    setShowNewModal(true)
  }

  const openTaskDetail = (task) => {
    setEditTitle(task.title)
    setEditDescription(task.description || '')
    setEditProjectId(task.projectId || state.projects[0]?.id || '')
    setEditStatus(task.status)
    setEditPriority(task.priority)
    setEditDueDate(task.dueDate || '')
    setEditAssigneeId(task.assigneeId || currentUserMember.id)
    setEditErrors({})
    setCommentText('')
    setCommentError('')
    setDetailTaskId(task.id)
  }

  const closeTaskDetail = () => {
    setDetailTaskId(null)
    setCommentText('')
    setCommentError('')
    setEditErrors({})
    if (searchParams.has('taskId')) {
      const next = new URLSearchParams(searchParams)
      next.delete('taskId')
      setSearchParams(next)
    }
  }

  const handleCreateTask = async (e) => {
    e.preventDefault()
    if (submitting) return
    if (!canEditTasksInProject(newProjectId)) {
      setNewErrors({ projectId: 'You do not have edit permissions in this project.' })
      return
    }
    const errors = {}
    if (!newTitle.trim()) {
      errors.title = 'Task title is required.'
    }
    if (!newProjectId) {
      errors.projectId = 'Please create or select a project first.'
    }
    if (Object.keys(errors).length > 0) {
      setNewErrors(errors)
      return
    }
    setSubmitting(true)
    try {
      const created = await addTask({
        title: newTitle,
        description: newDescription,
        projectId: newProjectId,
        status: newStatus,
        priority: newPriority,
        dueDate: newDueDate,
        assigneeId: newAssigneeId,
      })
      if (created) {
        setShowNewModal(false)
      }
    } finally {
      setSubmitting(false)
    }
  }

  const handleSaveEdit = async (e) => {
    e.preventDefault()
    if (!detailTask || submitting) return
    if (!canEditTasksInProject(detailTask.projectId)) {
      pushToast('Access denied: you do not have edit permissions in this project.', 'error')
      return
    }
    const errors = {}
    if (!editTitle.trim()) {
      errors.title = 'Task title is required.'
    }
    if (!editProjectId && state.projects.length > 0) {
      errors.projectId = 'Please select a project.'
    }
    if (Object.keys(errors).length > 0) {
      setEditErrors(errors)
      return
    }
    setSubmitting(true)
    try {
      const updated = await updateTask(detailTask.id, {
        title: editTitle.trim(),
        description: editDescription.trim(),
        projectId: editProjectId,
        status: editStatus,
        priority: editPriority,
        assigneeId: editAssigneeId,
        dueDate: editDueDate,
      })
      if (updated) {
        closeTaskDetail()
      }
    } finally {
      setSubmitting(false)
    }
  }

  const handleDropOnColumn = (e, statusId) => {
    e.preventDefault()
    const taskId = draggedTaskId || e.dataTransfer?.getData('text/plain')
    if (taskId) {
      const target = state.tasks.find((t) => t.id === taskId)
      if (target && !canEditTasksInProject(target.projectId)) {
        pushToast('Access denied: you cannot move tasks in this project.', 'error')
      } else {
        moveTask(taskId, statusId)
      }
    }
    setDraggedTaskId(null)
    setDragOverCol(null)
  }

  const stepStatus = (task, direction) => {
    if (!canEditTasksInProject(task.projectId)) {
      pushToast('Access denied: you cannot move tasks in this project.', 'error')
      return
    }
    const idx = TASK_STATUSES.findIndex((s) => s.id === task.status)
    const nextIdx = idx + direction
    if (nextIdx >= 0 && nextIdx < TASK_STATUSES.length) {
      moveTask(task.id, TASK_STATUSES[nextIdx].id)
    }
  }

  const handleCommentSubmit = async (e) => {
    e.preventDefault()
    if (!detailTask || commentSubmitting) return
    if (!canEditTasksInProject(detailTask.projectId)) {
      setCommentError('Access denied: Viewers cannot post comments in this project.')
      return
    }
    if (!commentText.trim()) {
      setCommentError('Please write a comment before posting.')
      return
    }
    setCommentSubmitting(true)
    try {
      const created = await addTaskComment(detailTask.id, commentText)
      if (created) {
        setCommentText('')
        setCommentError('')
      }
    } finally {
      setCommentSubmitting(false)
    }
  }

  const renderEmptyState = () => (
    <div className="empty-box">
      <i className="fa-regular fa-square-check"></i>
      <h4>
        {state.projects.length === 0
          ? 'Create a project first'
          : state.tasks.length === 0
            ? 'No tasks yet'
            : 'No tasks match your filters'}
      </h4>
      <p>
        {state.projects.length === 0
          ? 'Tasks belong to a project. Create a project before adding tasks.'
          : state.tasks.length === 0
            ? 'Add your first task to start tracking progress on the board.'
            : 'Try clearing your search or project/priority filters, or create a new task.'}
      </p>
      <div className="empty-actions">
        {hasActiveFilters && (
          <button type="button" className="btn-secondary" onClick={clearFilters}>
            Clear Filters
          </button>
        )}
        {state.projects.length === 0 ? (
          <button
            type="button"
            className="btn-primary"
            onClick={() => setActiveTab('projects')}
          >
            <i className="fa-regular fa-folder"></i> Go to Projects
          </button>
        ) : canCreateInCurrentScope ? (
          <button type="button" className="btn-primary" onClick={() => openNewTask('todo')}>
            <i className="fa-solid fa-plus"></i> New Task
          </button>
        ) : null}
      </div>
    </div>
  )

  return (
    <div>
      <TopBar
        title="Tasks"
        subtitle="Drag cards between columns or click any task to edit details and post comments."
        rightSlot={
          canCreateInCurrentScope ? (
            <button type="button" className="btn-primary" onClick={() => openNewTask('todo')}>
              <i className="fa-solid fa-plus"></i>
              New Task
            </button>
          ) : state.projects.length > 0 ? (
            <span className="permission-note">
              <i className="fa-solid fa-lock"></i> {selectedProjectRole || 'Restricted'}
            </span>
          ) : null
        }
      />

      {selectedProjectFilter !== 'all' && !projectMap[selectedProjectFilter] && (
        <div className="readonly-banner" role="status">
          <i className="fa-solid fa-lock"></i>
          <span>
            This project is private or unavailable. Only added project members can access its tasks.
          </span>
        </div>
      )}

      {(assigneeFilter === 'me' || dueFilter !== 'all') && (
        <div className="readonly-banner" role="status" style={{ justifyContent: 'space-between' }}>
          <span>
            <i className="fa-solid fa-filter"></i> Filtered view:{' '}
            {assigneeFilter === 'me' ? 'Assigned to me' : 'All assignees'}
            {dueFilter !== 'all'
              ? ` • ${
                  dueFilter === 'today'
                    ? 'Due Today'
                    : dueFilter === 'overdue'
                      ? 'Overdue'
                      : 'Upcoming (Next 7 days)'
                }`
              : ''}
          </span>
          <button
            type="button"
            className="text-link-btn"
            onClick={() => {
              const next = new URLSearchParams(searchParams)
              next.delete('assignee')
              next.delete('due')
              setSearchParams(next)
            }}
          >
            Show all tasks
          </button>
        </div>
      )}

      <section className="toolbar-row">
        <div className="search-box">
          <i className="fa-solid fa-magnifying-glass"></i>
          <input
            type="search"
            placeholder="Search tasks..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <select
          className="select-control"
          aria-label="Filter tasks by project"
          value={selectedProjectFilter}
          onChange={(e) => setSelectedProjectFilter(e.target.value)}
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
          aria-label="Filter tasks by priority"
          value={priorityFilter}
          onChange={(e) => setPriorityFilter(e.target.value)}
        >
          <option value="all">Priority: All</option>
          {PRIORITIES.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </select>

        <div className="view-options" aria-label="Task view mode">
          <button
            type="button"
            className={`view-btn solid-active ${viewMode === 'kanban' ? 'active' : ''}`}
            onClick={() => setViewMode('kanban')}
          >
            <i className="fa-solid fa-table-columns"></i>
            Kanban
          </button>
          <button
            type="button"
            className={`view-btn solid-active ${viewMode === 'list' ? 'active' : ''}`}
            onClick={() => setViewMode('list')}
          >
            <i className="fa-solid fa-list"></i>
            List
          </button>
        </div>
      </section>

      {filteredTasks.length === 0 ? (
        renderEmptyState()
      ) : viewMode === 'kanban' ? (
        <section className="kanban-board">
          {TASK_STATUSES.map((col, colIdx) => {
            const colTasks = filteredTasks.filter((t) => t.status === col.id)
            return (
              <div
                key={col.id}
                className={`task-column ${col.columnClass} ${
                  dragOverCol === col.id ? 'drag-over' : ''
                }`}
                onDragOver={(e) => {
                  e.preventDefault()
                  if (e.dataTransfer) e.dataTransfer.dropEffect = 'move'
                  if (dragOverCol !== col.id) setDragOverCol(col.id)
                }}
                onDragLeave={(e) => {
                  if (!e.currentTarget.contains(e.relatedTarget) && dragOverCol === col.id) {
                    setDragOverCol(null)
                  }
                }}
                onDrop={(e) => handleDropOnColumn(e, col.id)}
              >
                <div className="column-heading">
                  <h2>
                    {col.label} <span>({colTasks.length})</span>
                  </h2>
                  {canCreateInCurrentScope && (
                    <button
                      type="button"
                      className="column-add-btn"
                      title={`Add task to ${col.label}`}
                      onClick={() => openNewTask(col.id)}
                    >
                      <i className="fa-solid fa-plus"></i>
                    </button>
                  )}
                </div>

                {colTasks.length === 0 ? (
                  <div className="column-empty-drop">Drop a task here</div>
                ) : (
                  colTasks.map((task) => {
                    const assignee = memberMap[task.assigneeId]
                    const project = projectMap[task.projectId]
                    const overdue = isTaskOverdue(task)
                    const canEditTask = canEditTasksInProject(task.projectId)
                    const palette = assignee
                      ? AVATAR_PALETTES[assignee.paletteIndex % AVATAR_PALETTES.length]
                      : AVATAR_PALETTES[0]

                    return (
                      <article
                        key={task.id}
                        draggable={canEditTask}
                        className={`task-card ${draggedTaskId === task.id ? 'dragging' : ''}`}
                        onDragStart={(e) => {
                          if (!canEditTask) {
                            e.preventDefault()
                            return
                          }
                          if (e.dataTransfer) {
                            e.dataTransfer.setData('text/plain', task.id)
                            e.dataTransfer.effectAllowed = 'move'
                          }
                          setDraggedTaskId(task.id)
                        }}
                        onDragEnd={() => {
                          setDraggedTaskId(null)
                          setDragOverCol(null)
                        }}
                        onClick={() => openTaskDetail(task)}
                      >
                        <div className="task-card-top">
                          <div>
                            <h3>{task.title}</h3>
                            {project && <span className="task-project-tag">{project.name}</span>}
                          </div>
                          {canEditTask && (
                            <div
                              className="task-quick-move"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <button
                                type="button"
                                className="quick-move-btn"
                                disabled={colIdx === 0}
                                title="Move left"
                                aria-label="Move task left"
                                onClick={() => stepStatus(task, -1)}
                              >
                                <i className="fa-solid fa-chevron-left"></i>
                              </button>
                              <button
                                type="button"
                                className="quick-move-btn"
                                disabled={colIdx === TASK_STATUSES.length - 1}
                                title="Move right"
                                aria-label="Move task right"
                                onClick={() => stepStatus(task, 1)}
                              >
                                <i className="fa-solid fa-chevron-right"></i>
                              </button>
                            </div>
                          )}
                        </div>

                        <div className="task-badges-row">
                          <span className={`priority ${task.priority}`}>
                            {task.priority.charAt(0).toUpperCase() + task.priority.slice(1)}
                          </span>
                          {overdue && <span className="overdue-badge">Overdue</span>}
                        </div>

                        <div className="task-meta">
                          <div className="task-meta-left">
                            <span>
                              <i className="fa-regular fa-calendar"></i>{' '}
                              {formatShortDate(task.dueDate)}
                            </span>
                            {(task.comments?.length || 0) > 0 && (
                              <span>
                                <i className="fa-regular fa-comment"></i> {task.comments.length}
                              </span>
                            )}
                          </div>
                          <span
                            className="assignee"
                            style={{ background: palette.bg, color: palette.color }}
                            title={assignee?.name || 'Unassigned'}
                          >
                            {assignee?.initials || 'UN'}
                          </span>
                        </div>
                      </article>
                    )
                  })
                )}
              </div>
            )
          })}
        </section>
      ) : (
        <section className="task-list-view">
          <div className="list-header">
            <span>Task</span>
            <span>Project</span>
            <span>Status</span>
            <span>Priority</span>
            <span>Due date</span>
            <span>Assignee</span>
          </div>
          {filteredTasks.map((task) => {
            const assignee = memberMap[task.assigneeId]
            const project = projectMap[task.projectId]
            const canEditTask = canEditTasksInProject(task.projectId)
            return (
              <div
                key={task.id}
                className="list-row"
                onClick={() => openTaskDetail(task)}
              >
                <span style={{ fontWeight: 500 }}>{task.title}</span>
                <span style={{ color: '#6b746d' }}>{project?.name || '—'}</span>
                <span onClick={(e) => e.stopPropagation()}>
                  <select
                    className="select-control"
                    style={{ padding: '5px 8px', fontSize: '0.76rem' }}
                    aria-label={`Change status for ${task.title}`}
                    value={task.status}
                    disabled={!canEditTask}
                    onChange={(e) => moveTask(task.id, e.target.value)}
                  >
                    {TASK_STATUSES.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.label}
                      </option>
                    ))}
                  </select>
                </span>
                <span className={`priority ${task.priority}`}>
                  {task.priority.charAt(0).toUpperCase() + task.priority.slice(1)}
                </span>
                <span>{formatShortDate(task.dueDate)}</span>
                <span>{assignee?.initials || 'UN'}</span>
              </div>
            )
          })}
        </section>
      )}

      {showNewModal && (
        <Modal title="Create New Task" onClose={() => setShowNewModal(false)}>
          <form onSubmit={handleCreateTask} noValidate>
            <div className="form-group">
              <label htmlFor="task-title">Task Title</label>
              <input
                id="task-title"
                className={`form-input ${newErrors.title ? 'input-error' : ''}`}
                type="text"
                placeholder="e.g., Implement dark mode toggle"
                value={newTitle}
                onChange={(e) => {
                  setNewTitle(e.target.value)
                  if (newErrors.title) setNewErrors((prev) => ({ ...prev, title: '' }))
                }}
              />
              {newErrors.title && <p className="form-error">{newErrors.title}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="task-desc">Description</label>
              <textarea
                id="task-desc"
                className="form-textarea"
                rows={3}
                placeholder="Add acceptance criteria or context..."
                value={newDescription}
                onChange={(e) => setNewDescription(e.target.value)}
              />
            </div>

            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="task-project">Project</label>
                <select
                  id="task-project"
                  className={`form-select ${newErrors.projectId ? 'input-error' : ''}`}
                  value={newProjectId}
                  disabled={editableProjects.length === 0}
                  onChange={(e) => {
                    setNewProjectId(e.target.value)
                    if (newErrors.projectId) {
                      setNewErrors((prev) => ({ ...prev, projectId: '' }))
                    }
                  }}
                >
                  {editableProjects.length === 0 ? (
                    <option value="">No editable projects available</option>
                  ) : (
                    editableProjects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}
                      </option>
                    ))
                  )}
                </select>
                {newErrors.projectId && <p className="form-error">{newErrors.projectId}</p>}
              </div>
              <div className="form-group">
                <label htmlFor="task-status">Status</label>
                <select
                  id="task-status"
                  className="form-select"
                  value={newStatus}
                  onChange={(e) => setNewStatus(e.target.value)}
                >
                  {TASK_STATUSES.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="task-priority">Priority</label>
                <select
                  id="task-priority"
                  className="form-select"
                  value={newPriority}
                  onChange={(e) => setNewPriority(e.target.value)}
                >
                  {PRIORITIES.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="task-due">Due Date</label>
                <input
                  id="task-due"
                  className="form-input"
                  type="date"
                  value={newDueDate}
                  onChange={(e) => setNewDueDate(e.target.value)}
                />
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="task-assignee">Assignee</label>
              <select
                id="task-assignee"
                className="form-select"
                value={newAssigneeId}
                onChange={(e) => setNewAssigneeId(e.target.value)}
              >
                {getProjectMembers(newProjectId).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name} ({m.role})
                  </option>
                ))}
              </select>
            </div>

            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                disabled={submitting}
                onClick={() => setShowNewModal(false)}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={submitting}>
                {submitting ? 'Adding...' : 'Add Task'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {detailTask && (() => {
        const canEditDetail = canEditTasksInProject(detailTask.projectId)
        const detailRole = getProjectRole(detailTask.projectId)
        const detailProject = projectMap[detailTask.projectId]
        return (
        <Modal title="Task Details" wide onClose={closeTaskDetail}>
          {detailRole && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 10,
                marginBottom: 12,
              }}
            >
              <span style={{ fontSize: '0.8rem', color: '#6b746d' }}>
                Project: <strong>{detailProject?.name || 'Project'}</strong>
              </span>
              <span className={`role-pill-sm ${detailRole.toLowerCase()}`}>
                Project Role: {detailRole}
              </span>
            </div>
          )}

          {!canEditDetail && (
            <div className="readonly-banner" role="status">
              <i className="fa-solid fa-lock"></i>
              <span>
                Read-only access: you do not have edit permissions in this project.
              </span>
            </div>
          )}

          <form id="task-edit-form" onSubmit={handleSaveEdit} noValidate>
            <div className="form-group">
              <label htmlFor="edit-task-title">Title</label>
              <input
                id="edit-task-title"
                className={`form-input ${editErrors.title ? 'input-error' : ''}`}
                type="text"
                disabled={!canEditDetail}
                value={editTitle}
                onChange={(e) => {
                  setEditTitle(e.target.value)
                  if (editErrors.title) setEditErrors((prev) => ({ ...prev, title: '' }))
                }}
              />
              {editErrors.title && <p className="form-error">{editErrors.title}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="edit-task-desc">Description</label>
              <textarea
                id="edit-task-desc"
                className="form-textarea"
                rows={3}
                disabled={!canEditDetail}
                value={editDescription}
                placeholder="Add notes..."
                onChange={(e) => setEditDescription(e.target.value)}
              />
            </div>

            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="edit-task-project">Project</label>
                <select
                  id="edit-task-project"
                  className={`form-select ${editErrors.projectId ? 'input-error' : ''}`}
                  value={editProjectId}
                  disabled={!canEditDetail || editableProjects.length === 0}
                  onChange={(e) => {
                    setEditProjectId(e.target.value)
                    if (editErrors.projectId) {
                      setEditErrors((prev) => ({ ...prev, projectId: '' }))
                    }
                  }}
                >
                  {(canEditDetail ? editableProjects : state.projects).map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                {editErrors.projectId && <p className="form-error">{editErrors.projectId}</p>}
              </div>
              <div className="form-group">
                <label htmlFor="edit-task-status">Status</label>
                <select
                  id="edit-task-status"
                  className="form-select"
                  disabled={!canEditDetail}
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value)}
                >
                  {TASK_STATUSES.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="edit-task-priority">Priority</label>
                <select
                  id="edit-task-priority"
                  className="form-select"
                  disabled={!canEditDetail}
                  value={editPriority}
                  onChange={(e) => setEditPriority(e.target.value)}
                >
                  {PRIORITIES.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.label}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-group">
                <label htmlFor="edit-task-due">Due Date</label>
                <input
                  id="edit-task-due"
                  className="form-input"
                  type="date"
                  disabled={!canEditDetail}
                  value={editDueDate}
                  onChange={(e) => setEditDueDate(e.target.value)}
                />
              </div>
            </div>

            <div className="form-group">
              <label htmlFor="edit-task-assignee">Assignee</label>
              <select
                id="edit-task-assignee"
                className="form-select"
                disabled={!canEditDetail}
                value={editAssigneeId}
                onChange={(e) => setEditAssigneeId(e.target.value)}
              >
                {getProjectMembers(editProjectId).map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
          </form>

          <div className="comments-section">
            <h4>Comments ({detailTask.comments?.length || 0})</h4>
            {(detailTask.comments || []).length === 0 ? (
              <p style={{ fontSize: '0.8rem', color: '#6b746d', marginBottom: 8 }}>
                No comments yet. Start the discussion below!
              </p>
            ) : (
              detailTask.comments.map((c) => {
                const author = memberMap[c.authorId]
                const pal = author
                  ? AVATAR_PALETTES[author.paletteIndex % AVATAR_PALETTES.length]
                  : AVATAR_PALETTES[0]
                return (
                  <div key={c.id} className="comment-item">
                    <span
                      className="assignee"
                      style={{ flexShrink: 0, background: pal.bg, color: pal.color }}
                    >
                      {author?.initials || 'UN'}
                    </span>
                    <div className="comment-body">
                      <div className="comment-meta">
                        <strong>{author?.name || 'Team Member'}</strong>
                        <span>{formatRelativeTime(c.createdAt)}</span>
                      </div>
                      <p className="comment-text">{c.text}</p>
                    </div>
                  </div>
                )
              })
            )}

            {canEditDetail && (
              <>
                <form className="comment-form" onSubmit={handleCommentSubmit} noValidate>
                  <input
                    className={`form-input ${commentError ? 'input-error' : ''}`}
                    type="text"
                    placeholder="Write a comment..."
                    value={commentText}
                    onChange={(e) => {
                      setCommentText(e.target.value)
                      if (commentError) setCommentError('')
                    }}
                  />
                  <button type="submit" className="btn-primary" disabled={commentSubmitting}>
                    {commentSubmitting ? 'Posting...' : 'Post'}
                  </button>
                </form>
                {commentError && <p className="form-error">{commentError}</p>}
              </>
            )}
          </div>

          <div className="modal-footer modal-footer-split">
            {canDeleteTask(detailTask) ? (
              <button
                type="button"
                className="btn-danger"
                disabled={submitting}
                onClick={() => setConfirmDeleteTask(detailTask)}
              >
                <i className="fa-regular fa-trash-can"></i> Delete Task
              </button>
            ) : (
              <span className="permission-note">
                <i className="fa-solid fa-lock"></i>{' '}
                {canEditDetail ? 'Only Project Admins can delete' : 'Read-only access'}
              </span>
            )}
            <div className="modal-footer-right">
              <button
                type="button"
                className="btn-secondary"
                disabled={submitting}
                onClick={closeTaskDetail}
              >
                {canEditDetail ? 'Cancel' : 'Close'}
              </button>
              {canEditDetail && (
                <button
                  type="submit"
                  form="task-edit-form"
                  className="btn-primary"
                  disabled={submitting}
                >
                  {submitting ? 'Saving...' : 'Save Changes'}
                </button>
              )}
            </div>
          </div>
        </Modal>
        )
      })()}

      {confirmDeleteTask && (
        <Modal
          title="Delete Task"
          onClose={() => {
            if (!submitting) setConfirmDeleteTask(null)
          }}
        >
          <p className="confirm-text">
            Are you sure you want to delete <strong>{confirmDeleteTask.title}</strong>? This action
            cannot be undone.
          </p>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              disabled={submitting}
              onClick={() => setConfirmDeleteTask(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn-danger"
              disabled={submitting}
              onClick={async () => {
                if (submitting) return
                setSubmitting(true)
                try {
                  const deleted = await deleteTask(confirmDeleteTask.id)
                  if (deleted) {
                    setConfirmDeleteTask(null)
                    closeTaskDetail()
                  }
                } finally {
                  setSubmitting(false)
                }
              }}
            >
              <i className="fa-regular fa-trash-can"></i>{' '}
              {submitting ? 'Deleting...' : 'Delete Task'}
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}
