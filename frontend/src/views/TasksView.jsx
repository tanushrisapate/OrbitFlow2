import { useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import {
  AVATAR_PALETTES,
  PRIORITIES,
  TASK_STATUSES,
  formatRelativeTime,
  formatShortDate,
  isTaskOverdue,
} from '../data/initialData'

export default function TasksView() {
  const {
    state,
    selectedProjectFilter,
    setSelectedProjectFilter,
    addTask,
    moveTask,
    updateTask,
    deleteTask,
    addTaskComment,
  } = useOrbit()

  const [viewMode, setViewMode] = useState(state.settings.defaultView || 'kanban')
  const [search, setSearch] = useState('')
  const [priorityFilter, setPriorityFilter] = useState('all')
  const [draggedTaskId, setDraggedTaskId] = useState(null)
  const [dragOverCol, setDragOverCol] = useState(null)

  const [showNewModal, setShowNewModal] = useState(false)
  const [detailTaskId, setDetailTaskId] = useState(null)
  const [commentText, setCommentText] = useState('')

  // New Task form state
  const [newTitle, setNewTitle] = useState('')
  const [newDescription, setNewDescription] = useState('')
  const [newProjectId, setNewProjectId] = useState(state.projects[0]?.id || '')
  const [newStatus, setNewStatus] = useState('todo')
  const [newPriority, setNewPriority] = useState('medium')
  const [newDueDate, setNewDueDate] = useState('2026-12-18')
  const [newAssigneeId, setNewAssigneeId] = useState(state.members[0]?.id || 'm-ts')

  const memberMap = useMemo(
    () => Object.fromEntries(state.members.map((m) => [m.id, m])),
    [state.members],
  )
  const projectMap = useMemo(
    () => Object.fromEntries(state.projects.map((p) => [p.id, p])),
    [state.projects],
  )

  const filteredTasks = useMemo(() => {
    const q = search.trim().toLowerCase()
    return state.tasks.filter((t) => {
      if (selectedProjectFilter !== 'all' && t.projectId !== selectedProjectFilter) return false
      if (priorityFilter !== 'all' && t.priority !== priorityFilter) return false
      if (q && !t.title.toLowerCase().includes(q) && !(t.description || '').toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [priorityFilter, search, selectedProjectFilter, state.tasks])

  const detailTask = useMemo(
    () => state.tasks.find((t) => t.id === detailTaskId) || null,
    [detailTaskId, state.tasks],
  )

  const openNewTask = (status = 'todo') => {
    setNewTitle('')
    setNewDescription('')
    setNewProjectId(
      selectedProjectFilter !== 'all'
        ? selectedProjectFilter
        : state.projects[0]?.id || '',
    )
    setNewStatus(status)
    setNewPriority('medium')
    setNewDueDate('2026-12-18')
    setNewAssigneeId(state.members[0]?.id || 'm-ts')
    setShowNewModal(true)
  }

  const handleCreateTask = (e) => {
    e.preventDefault()
    if (!newTitle.trim()) return
    addTask({
      title: newTitle,
      description: newDescription,
      projectId: newProjectId,
      status: newStatus,
      priority: newPriority,
      dueDate: newDueDate,
      assigneeId: newAssigneeId,
    })
    setShowNewModal(false)
  }

  const handleDropOnColumn = (statusId) => {
    if (draggedTaskId) {
      moveTask(draggedTaskId, statusId)
    }
    setDraggedTaskId(null)
    setDragOverCol(null)
  }

  const stepStatus = (task, direction) => {
    const idx = TASK_STATUSES.findIndex((s) => s.id === task.status)
    const nextIdx = idx + direction
    if (nextIdx >= 0 && nextIdx < TASK_STATUSES.length) {
      moveTask(task.id, TASK_STATUSES[nextIdx].id)
    }
  }

  const handleCommentSubmit = (e) => {
    e.preventDefault()
    if (!detailTask || !commentText.trim()) return
    addTaskComment(detailTask.id, commentText)
    setCommentText('')
  }

  return (
    <div>
      <TopBar
        title="Tasks"
        subtitle="Drag cards between columns or click any task to edit details and post comments."
        rightSlot={
          <button type="button" className="btn-primary" onClick={() => openNewTask('todo')}>
            <i className="fa-solid fa-plus"></i>
            New Task
          </button>
        }
      />

      <section className="toolbar-row">
        <div className="search-box">
          <i className="fa-solid fa-magnifying-glass"></i>
          <input
            type="text"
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

      {viewMode === 'kanban' ? (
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
                  if (dragOverCol !== col.id) setDragOverCol(col.id)
                }}
                onDragLeave={() => {
                  if (dragOverCol === col.id) setDragOverCol(null)
                }}
                onDrop={() => handleDropOnColumn(col.id)}
              >
                <div className="column-heading">
                  <h2>
                    {col.label} <span>({colTasks.length})</span>
                  </h2>
                  <button
                    type="button"
                    className="column-add-btn"
                    title={`Add task to ${col.label}`}
                    onClick={() => openNewTask(col.id)}
                  >
                    <i className="fa-solid fa-plus"></i>
                  </button>
                </div>

                {colTasks.length === 0 ? (
                  <div
                    style={{
                      padding: '24px 10px',
                      textAlign: 'center',
                      fontSize: '0.78rem',
                      color: '#6b746d',
                      border: '1px dashed rgba(0,0,0,0.12)',
                      borderRadius: 10,
                    }}
                  >
                    Drop a task here
                  </div>
                ) : (
                  colTasks.map((task) => {
                    const assignee = memberMap[task.assigneeId]
                    const project = projectMap[task.projectId]
                    const overdue = isTaskOverdue(task)
                    const palette = assignee
                      ? AVATAR_PALETTES[assignee.paletteIndex % AVATAR_PALETTES.length]
                      : AVATAR_PALETTES[0]

                    return (
                      <article
                        key={task.id}
                        draggable
                        className={`task-card ${draggedTaskId === task.id ? 'dragging' : ''}`}
                        onDragStart={() => setDraggedTaskId(task.id)}
                        onDragEnd={() => {
                          setDraggedTaskId(null)
                          setDragOverCol(null)
                        }}
                        onClick={() => setDetailTaskId(task.id)}
                      >
                        <div className="task-card-top">
                          <div>
                            <h3>{task.title}</h3>
                            {project && <span className="task-project-tag">{project.name}</span>}
                          </div>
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
          {filteredTasks.length === 0 ? (
            <div style={{ padding: 28, textAlign: 'center', color: '#6b746d', fontSize: '0.88rem' }}>
              No tasks match your filters.
            </div>
          ) : (
            filteredTasks.map((task) => {
              const assignee = memberMap[task.assigneeId]
              const project = projectMap[task.projectId]
              return (
                <div
                  key={task.id}
                  className="list-row"
                  onClick={() => setDetailTaskId(task.id)}
                >
                  <span style={{ fontWeight: 500 }}>{task.title}</span>
                  <span style={{ color: '#6b746d' }}>{project?.name || '—'}</span>
                  <span onClick={(e) => e.stopPropagation()}>
                    <select
                      className="select-control"
                      style={{ padding: '5px 8px', fontSize: '0.76rem' }}
                      aria-label={`Change status for ${task.title}`}
                      value={task.status}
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
            })
          )}
        </section>
      )}

      {showNewModal && (
        <Modal title="Create New Task" onClose={() => setShowNewModal(false)}>
          <form onSubmit={handleCreateTask}>
            <div className="form-group">
              <label htmlFor="task-title">Task Title</label>
              <input
                id="task-title"
                className="form-input"
                type="text"
                required
                placeholder="e.g., Implement dark mode toggle"
                value={newTitle}
                onChange={(e) => setNewTitle(e.target.value)}
              />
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
                  className="form-select"
                  value={newProjectId}
                  onChange={(e) => setNewProjectId(e.target.value)}
                >
                  {state.projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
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
                {state.members.map((m) => (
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
                onClick={() => setShowNewModal(false)}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary">
                Add Task
              </button>
            </div>
          </form>
        </Modal>
      )}

      {detailTask && (
        <Modal
          title="Task Details"
          wide
          onClose={() => {
            setDetailTaskId(null)
            setCommentText('')
          }}
        >
          <div className="form-group">
            <label htmlFor="edit-task-title">Title</label>
            <input
              id="edit-task-title"
              className="form-input"
              type="text"
              value={detailTask.title}
              onChange={(e) => updateTask(detailTask.id, { title: e.target.value })}
            />
          </div>

          <div className="form-group">
            <label htmlFor="edit-task-desc">Description</label>
            <textarea
              id="edit-task-desc"
              className="form-textarea"
              rows={3}
              value={detailTask.description || ''}
              placeholder="Add notes..."
              onChange={(e) => updateTask(detailTask.id, { description: e.target.value })}
            />
          </div>

          <div className="form-row-2">
            <div className="form-group">
              <label htmlFor="edit-task-status">Status</label>
              <select
                id="edit-task-status"
                className="form-select"
                value={detailTask.status}
                onChange={(e) => moveTask(detailTask.id, e.target.value)}
              >
                {TASK_STATUSES.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="form-group">
              <label htmlFor="edit-task-priority">Priority</label>
              <select
                id="edit-task-priority"
                className="form-select"
                value={detailTask.priority}
                onChange={(e) => updateTask(detailTask.id, { priority: e.target.value })}
              >
                {PRIORITIES.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="form-row-2">
            <div className="form-group">
              <label htmlFor="edit-task-assignee">Assignee</label>
              <select
                id="edit-task-assignee"
                className="form-select"
                value={detailTask.assigneeId}
                onChange={(e) => updateTask(detailTask.id, { assigneeId: e.target.value })}
              >
                {state.members.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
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
                value={detailTask.dueDate || ''}
                onChange={(e) => updateTask(detailTask.id, { dueDate: e.target.value })}
              />
            </div>
          </div>

          <div className="comments-section">
            <h4>Comments ({detailTask.comments?.length || 0})</h4>
            {(detailTask.comments || []).length === 0 ? (
              <p style={{ fontSize: '0.8rem', color: '#6b746d', marginBottom: 8 }}>
                No comments yet. Start the discussion below!
              </p>
            ) : (
              detailTask.comments.map((c) => {
                const author = memberMap[c.authorId]
                return (
                  <div key={c.id} className="comment-item">
                    <span className="assignee" style={{ flexShrink: 0 }}>
                      {author?.initials || 'TS'}
                    </span>
                    <div style={{ flex: 1 }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem' }}>
                        <strong>{author?.name || 'Team Member'}</strong>
                        <span style={{ color: '#6b746d' }}>{formatRelativeTime(c.createdAt)}</span>
                      </div>
                      <p style={{ fontSize: '0.82rem', marginTop: 3 }}>{c.text}</p>
                    </div>
                  </div>
                )
              })
            )}

            <form className="comment-form" onSubmit={handleCommentSubmit}>
              <input
                className="form-input"
                type="text"
                placeholder="Write a comment..."
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
              />
              <button type="submit" className="btn-primary">
                Post
              </button>
            </form>
          </div>

          <div className="modal-footer" style={{ justifyContent: 'space-between' }}>
            <button
              type="button"
              className="btn-danger"
              onClick={() => {
                deleteTask(detailTask.id)
                setDetailTaskId(null)
              }}
            >
              <i className="fa-regular fa-trash-can"></i> Delete Task
            </button>
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setDetailTaskId(null)}
            >
              Done
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}
