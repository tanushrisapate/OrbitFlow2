import { useCallback, useEffect, useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import {
  AVATAR_PALETTES,
  PROJECT_SYMBOLS,
  formatShortDate,
  getOffsetIsoDate,
} from '../data/initialData'

export default function ProjectsView() {
  const {
    state,
    currentUserMember,
    canManageWorkspace,
    canCreateProjectInWorkspace,
    canCreateAnyProject,
    getProjectRole,
    canManageProject,
    canDeleteProject,
    refreshProjectMembers,
    inviteProjectMember,
    updateProjectMemberRole,
    removeProjectMember,
    setActiveTab,
    selectedWorkspaceFilter,
    setSelectedWorkspaceFilter,
    openProjectTasks,
    addProject,
    updateProject,
    deleteProject,
  } = useOrbit()

  const creatableWorkspaces = useMemo(
    () => state.workspaces.filter((ws) => canCreateProjectInWorkspace(ws.id)),
    [canCreateProjectInWorkspace, state.workspaces],
  )

  const canCreateInCurrentFilter =
    selectedWorkspaceFilter !== 'all'
      ? canCreateProjectInWorkspace(selectedWorkspaceFilter)
      : canCreateAnyProject

  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('all')
  const [sortBy, setSortBy] = useState('recent')
  const [openMenuId, setOpenMenuId] = useState(null)
  const [modalMode, setModalMode] = useState(null)
  const [membersModalProjId, setMembersModalProjId] = useState(null)
  const [inviteMemberId, setInviteMemberId] = useState('')
  const [inviteRole, setInviteRole] = useState('Member')
  const [memberActionBusy, setMemberActionBusy] = useState(false)
  const [confirmDeleteProject, setConfirmDeleteProject] = useState(null)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [workspaceId, setWorkspaceId] = useState(creatableWorkspaces[0]?.id || '')
  const [dueDate, setDueDate] = useState(() => getOffsetIsoDate(14))
  const [symbolIdx, setSymbolIdx] = useState(0)
  const [memberIds, setMemberIds] = useState(() =>
    currentUserMember?.id ? [currentUserMember.id] : [],
  )
  const [formErrors, setFormErrors] = useState({})
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!openMenuId) return
    const handleOutside = (e) => {
      if (!e.target.closest?.('.project-card-actions')) {
        setOpenMenuId(null)
      }
    }
    const handleEsc = (e) => {
      if (e.key === 'Escape') setOpenMenuId(null)
    }
    document.addEventListener('mousedown', handleOutside)
    window.addEventListener('keydown', handleEsc)
    return () => {
      document.removeEventListener('mousedown', handleOutside)
      window.removeEventListener('keydown', handleEsc)
    }
  }, [openMenuId])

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

  const hasActiveFilters =
    search.trim() !== '' || selectedWorkspaceFilter !== 'all' || statusFilter !== 'all'

  const clearFilters = () => {
    setSearch('')
    setSelectedWorkspaceFilter('all')
    setStatusFilter('all')
  }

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

  const membersModalProj = useMemo(
    () => state.projects.find((p) => p.id === membersModalProjId) || null,
    [membersModalProjId, state.projects],
  )

  const activeRoster = useMemo(() => {
    if (!membersModalProj) return []
    const fromApi = state.projectMembersByProjectId?.[membersModalProj.id]
    if (fromApi && fromApi.length > 0) {
      return fromApi.map((entry) => ({
        ...entry,
        role: entry.role === 'Owner' ? 'Admin' : entry.role,
      }))
    }
    return (membersModalProj.memberIds || [])
      .map((id) => memberMap[id])
      .filter(Boolean)
      .map((m) => ({
        projectId: membersModalProj.id,
        memberId: m.id,
        role: m.id === currentUserMember.id ? 'Admin' : 'Member',
        name: m.name,
        initials: m.initials,
        email: m.email,
        paletteIndex: m.paletteIndex,
      }))
  }, [currentUserMember.id, memberMap, membersModalProj, state.projectMembersByProjectId])

  const getWorkspaceMembersList = useCallback(
    (wsId) => {
      if (!wsId) return []
      const apiRoster = state.workspaceMembersByWsId?.[wsId]
      if (apiRoster && apiRoster.length > 0) {
        return apiRoster.map((entry) => ({
          id: entry.memberId,
          name: entry.name,
          email: entry.email,
          initials: entry.initials,
          paletteIndex: entry.paletteIndex,
        }))
      }
      const ws = workspaceMap[wsId]
      return (ws?.memberIds || []).map((id) => memberMap[id]).filter(Boolean)
    },
    [memberMap, state.workspaceMembersByWsId, workspaceMap],
  )

  const invitableMembers = useMemo(() => {
    if (!membersModalProj) return []
    const existingIds = new Set(activeRoster.map((m) => m.memberId))
    return getWorkspaceMembersList(membersModalProj.workspaceId).filter(
      (m) => !existingIds.has(m.id),
    )
  }, [activeRoster, getWorkspaceMembersList, membersModalProj])

  const openCreateModal = () => {
    const defaultWs =
      selectedWorkspaceFilter !== 'all' && canCreateProjectInWorkspace(selectedWorkspaceFilter)
        ? selectedWorkspaceFilter
        : creatableWorkspaces[0]?.id || ''
    setName('')
    setDescription('')
    setWorkspaceId(defaultWs)
    setDueDate(getOffsetIsoDate(14))
    setSymbolIdx(0)
    setMemberIds(currentUserMember?.id ? [currentUserMember.id] : [])
    setFormErrors({})
    setSubmitting(false)
    setModalMode({ type: 'create' })
  }

  const openEditModal = (project) => {
    setName(project.name)
    setDescription(project.description || '')
    setWorkspaceId(project.workspaceId || state.workspaces[0]?.id || '')
    setDueDate(project.dueDate || '')
    const foundIdx = PROJECT_SYMBOLS.findIndex((s) => s.symbol === project.symbol)
    setSymbolIdx(foundIdx >= 0 ? foundIdx : 0)
    setMemberIds(project.memberIds || [])
    setFormErrors({})
    setSubmitting(false)
    setModalMode({ type: 'edit', project })
    setOpenMenuId(null)
  }

  const openMembersModal = (project) => {
    setOpenMenuId(null)
    setInviteMemberId('')
    setInviteRole('Member')
    setMembersModalProjId(project.id)
    refreshProjectMembers(project.id)
  }

  const toggleMember = (id) => {
    const projectRoster = state.projectMembersByProjectId?.[modalMode?.project?.id] || []
    const adminIds = projectRoster
      .filter((pm) => pm.role === 'Admin' || pm.role === 'Owner')
      .map((pm) => pm.memberId)
    const isSoleAdminChip =
      modalMode?.type === 'create'
        ? currentUserMember?.id === id
        : adminIds.includes(id) &&
          adminIds.filter((aid) => memberIds.includes(aid)).length <= 1 &&
          memberIds.includes(id)
    if (isSoleAdminChip) return
    setMemberIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (submitting) return
    const errors = {}
    if (!name.trim()) {
      errors.name = 'Project name is required.'
    }
    if (!workspaceId) {
      errors.workspaceId = 'Please create or select a workspace first.'
    }
    if (Object.keys(errors).length > 0) {
      setFormErrors(errors)
      return
    }
    const chosen = PROJECT_SYMBOLS[symbolIdx] || PROJECT_SYMBOLS[0]
    setFormErrors({})
    setSubmitting(true)
    try {
      if (modalMode.type === 'create') {
        await addProject({
          name: name.trim(),
          description,
          workspaceId,
          dueDate,
          symbol: chosen.symbol,
          variant: chosen.variant,
          memberIds,
        })
      } else if (modalMode.type === 'edit') {
        await updateProject(modalMode.project.id, {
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
    } catch (err) {
      setFormErrors({ server: err?.message || 'Unable to save project.' })
    } finally {
      setSubmitting(false)
    }
  }

  const handleInviteSubmit = async (e) => {
    e.preventDefault()
    if (!membersModalProj || !inviteMemberId) return
    setMemberActionBusy(true)
    try {
      await inviteProjectMember(membersModalProj.id, {
        memberId: inviteMemberId,
        role: inviteRole,
      })
      setInviteMemberId('')
      setInviteRole('Member')
    } catch {
      // toast handled in context
    } finally {
      setMemberActionBusy(false)
    }
  }

  const canManageModalProj = membersModalProj ? canManageProject(membersModalProj.id) : false
  const modalProjRole = membersModalProj ? getProjectRole(membersModalProj.id) : null
  const modalProjAdminCount = activeRoster.filter(
    (entry) => entry.role === 'Admin' || entry.role === 'Owner',
  ).length

  return (
    <div>
      <TopBar
        title="Projects"
        subtitle="Plan, track, and click any project to jump straight into its tasks."
        rightSlot={
          canCreateInCurrentFilter ? (
            <button type="button" className="btn-primary" onClick={openCreateModal}>
              <i className="fa-solid fa-plus"></i>
              New Project
            </button>
          ) : (
            <span className="permission-note">
              <i className="fa-solid fa-lock"></i> Join or create a workspace
            </span>
          )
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
          <h4>
            {state.workspaces.length === 0
              ? 'Create a workspace first'
              : state.projects.length === 0
                ? 'No projects yet'
                : 'No projects found'}
          </h4>
          <p>
            {state.workspaces.length === 0
              ? 'Projects belong to a workspace. Create a workspace before adding projects.'
              : state.projects.length === 0
                ? 'Start your first project to organize tasks and track progress.'
                : 'Adjust your workspace/status filters or start a new project.'}
          </p>
          <div className="empty-actions">
            {hasActiveFilters && (
              <button type="button" className="btn-secondary" onClick={clearFilters}>
                Clear Filters
              </button>
            )}
            {state.workspaces.length === 0 ? (
              <button
                type="button"
                className="btn-primary"
                onClick={() => setActiveTab('workspaces')}
              >
                <i className="fa-solid fa-table-cells-large"></i> Go to Workspaces
              </button>
            ) : canCreateInCurrentFilter ? (
              <button type="button" className="btn-primary" onClick={openCreateModal}>
                <i className="fa-solid fa-plus"></i> New Project
              </button>
            ) : null}
          </div>
        </div>
      ) : (
        <div className="project-list">
          {filtered.map((project) => {
            const ws = workspaceMap[project.workspaceId]
            const members = (project.memberIds || []).map((id) => memberMap[id]).filter(Boolean)
            const myRole = getProjectRole(project.id)
            const canEditProj = canManageProject(project.id)
            const canDelProj = canDeleteProject(project.id)
            return (
              <article
                key={project.id}
                className={`project-card ${openMenuId === project.id ? 'menu-open' : ''}`}
              >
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
                    {myRole && (
                      <span className={`role-pill-sm ${myRole.toLowerCase()}`}>{myRole}</span>
                    )}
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
                    className="btn-secondary"
                    style={{ padding: '6px 10px', fontSize: '0.78rem' }}
                    aria-label={`Members for ${project.name}`}
                    onClick={() => openMembersModal(project)}
                  >
                    <i className="fa-solid fa-users"></i> Members
                  </button>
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
                        onClick={() => {
                          setOpenMenuId(null)
                          openProjectTasks(project.id)
                        }}
                      >
                        <i className="fa-regular fa-square-check"></i>
                        <span>View Tasks</span>
                      </button>
                      <button
                        type="button"
                        className="popover-item"
                        onClick={() => openMembersModal(project)}
                      >
                        <i className="fa-solid fa-users"></i>
                        <span>{canEditProj ? 'Manage Members' : 'View Members'}</span>
                      </button>
                      {canEditProj && (
                        <button
                          type="button"
                          className="popover-item"
                          onClick={() => openEditModal(project)}
                        >
                          <i className="fa-regular fa-pen-to-square"></i>
                          <span>Edit Project</span>
                        </button>
                      )}
                      {canDelProj && (
                        <button
                          type="button"
                          className="popover-item danger"
                          onClick={() => {
                            setOpenMenuId(null)
                            setConfirmDeleteProject(project)
                          }}
                        >
                          <i className="fa-regular fa-trash-can"></i>
                          <span>Delete Project</span>
                        </button>
                      )}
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
          <form onSubmit={handleSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="proj-name">Project Name</label>
              <input
                id="proj-name"
                className={`form-input ${formErrors.name ? 'input-error' : ''}`}
                type="text"
                placeholder="e.g., Customer Portal v2"
                value={name}
                onChange={(e) => {
                  setName(e.target.value)
                  if (formErrors.name) setFormErrors((prev) => ({ ...prev, name: '' }))
                }}
              />
              {formErrors.name && <p className="form-error">{formErrors.name}</p>}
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
                  className={`form-select ${formErrors.workspaceId ? 'input-error' : ''}`}
                  value={workspaceId}
                  disabled={
                    modalMode.type === 'create'
                      ? creatableWorkspaces.length === 0
                      : !canManageWorkspace(modalMode.project.workspaceId)
                  }
                  onChange={(e) => {
                    const nextWsId = e.target.value
                    setWorkspaceId(nextWsId)
                    if (modalMode.type === 'create') {
                      setMemberIds(currentUserMember?.id ? [currentUserMember.id] : [])
                    }
                    if (formErrors.workspaceId) {
                      setFormErrors((prev) => ({ ...prev, workspaceId: '' }))
                    }
                  }}
                >
                  {(() => {
                    const wsOptions =
                      modalMode.type === 'edit'
                        ? state.workspaces.filter(
                            (ws) =>
                              ws.id === modalMode.project.workspaceId ||
                              canManageWorkspace(ws.id),
                          )
                        : creatableWorkspaces
                    return wsOptions.length === 0 ? (
                      <option value="">No available workspaces</option>
                    ) : (
                      wsOptions.map((ws) => (
                        <option key={ws.id} value={ws.id}>
                          {ws.name}
                        </option>
                      ))
                    )
                  })()}
                </select>
                {formErrors.workspaceId && <p className="form-error">{formErrors.workspaceId}</p>}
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
              <label>Workspace Members</label>
              <div className="chip-picker">
                {getWorkspaceMembersList(workspaceId).map((m) => {
                  const projectRoster = state.projectMembersByProjectId?.[modalMode?.project?.id] || []
                  const adminIds = projectRoster
                    .filter((pm) => pm.role === 'Admin' || pm.role === 'Owner')
                    .map((pm) => pm.memberId)
                  const isLockedAdminChip =
                    modalMode.type === 'create'
                      ? currentUserMember?.id === m.id
                      : adminIds.includes(m.id) &&
                        adminIds.filter((aid) => memberIds.includes(aid)).length <= 1 &&
                        memberIds.includes(m.id)
                  const isAdminInProject =
                    modalMode.type === 'create'
                      ? currentUserMember?.id === m.id
                      : adminIds.includes(m.id)
                  return (
                    <button
                      key={m.id}
                      type="button"
                      disabled={isLockedAdminChip}
                      className={`picker-chip ${memberIds.includes(m.id) ? 'selected' : ''}`}
                      onClick={() => toggleMember(m.id)}
                      title={isLockedAdminChip ? 'Project must retain at least one Admin' : m.name}
                    >
                      <span>
                        {m.name}
                        {isAdminInProject ? ' (Admin)' : ''}
                      </span>
                    </button>
                  )
                })}
              </div>
            </div>

            {formErrors.server && (
              <p className="form-error" style={{ marginBottom: 10 }}>
                {formErrors.server}
              </p>
            )}

            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                disabled={submitting}
                onClick={() => setModalMode(null)}
              >
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={submitting}>
                {submitting
                  ? modalMode.type === 'create'
                    ? 'Creating...'
                    : 'Saving...'
                  : modalMode.type === 'create'
                    ? 'Create Project'
                    : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {membersModalProj && (
        <Modal
          title={`Members • ${membersModalProj.name}`}
          wide
          onClose={() => setMembersModalProjId(null)}
        >
          <div className="ws-members-list">
            {activeRoster.map((entry) => {
              const palette =
                AVATAR_PALETTES[(entry.paletteIndex || 0) % AVATAR_PALETTES.length]
              const normalizedRole = entry.role === 'Owner' ? 'Admin' : entry.role
              const isLastAdmin = normalizedRole === 'Admin' && modalProjAdminCount <= 1
              return (
                <div key={entry.memberId} className="ws-member-row">
                  <div className="member-identity">
                    <span
                      className="avatar-pill"
                      style={{ background: palette.bg, color: palette.color }}
                    >
                      {entry.initials}
                    </span>
                    <div>
                      <strong>{entry.name}</strong>
                      <small>{entry.email}</small>
                    </div>
                  </div>

                  <div className="ws-member-controls">
                    {canManageModalProj && !isLastAdmin ? (
                      <>
                        <select
                          className="select-control"
                          aria-label={`Project role for ${entry.name}`}
                          value={normalizedRole}
                          disabled={memberActionBusy}
                          onChange={async (e) => {
                            const nextRole = e.target.value
                            setMemberActionBusy(true)
                            try {
                              await updateProjectMemberRole(
                                membersModalProj.id,
                                entry.memberId,
                                nextRole,
                              )
                            } catch {
                              // toast handled in context
                            } finally {
                              setMemberActionBusy(false)
                            }
                          }}
                        >
                          <option value="Admin">Admin</option>
                          <option value="Member">Member</option>
                        </select>
                        <button
                          type="button"
                          className="btn-secondary"
                          disabled={memberActionBusy}
                          onClick={async () => {
                            setMemberActionBusy(true)
                            try {
                              await removeProjectMember(membersModalProj.id, entry.memberId)
                            } catch {
                              // toast handled in context
                            } finally {
                              setMemberActionBusy(false)
                            }
                          }}
                        >
                          Remove
                        </button>
                      </>
                    ) : (
                      <span
                        className={`role-pill-sm ${normalizedRole.toLowerCase()}`}
                        title={
                          isLastAdmin
                            ? 'Project must retain at least one Admin'
                            : `Project role: ${normalizedRole}`
                        }
                      >
                        {normalizedRole}
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>

          {canManageModalProj && (
            <form className="ws-member-invite-form" onSubmit={handleInviteSubmit}>
              <h4>Add Workspace Member to Project</h4>
              <div className="ws-invite-row">
                <select
                  className="select-control"
                  aria-label="Select workspace member to add to project"
                  value={inviteMemberId}
                  onChange={(e) => setInviteMemberId(e.target.value)}
                >
                  <option value="">
                    {invitableMembers.length === 0
                      ? 'All workspace members already added'
                      : 'Choose workspace member...'}
                  </option>
                  {invitableMembers.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name} ({m.email})
                    </option>
                  ))}
                </select>

                <select
                  className="select-control"
                  aria-label="Project role"
                  value={inviteRole}
                  onChange={(e) => setInviteRole(e.target.value)}
                >
                  <option value="Member">Member</option>
                  <option value="Admin">Admin</option>
                </select>

                <button
                  type="submit"
                  className="btn-primary"
                  disabled={!inviteMemberId || memberActionBusy}
                >
                  Add
                </button>
              </div>
            </form>
          )}

          {!canManageModalProj && (
            <p className="permission-note" style={{ marginTop: 14 }}>
              <i className="fa-solid fa-lock"></i> You are a {modalProjRole || 'Member'} in this
              project. Only Project Admins can manage project members and roles.
            </p>
          )}

          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setMembersModalProjId(null)}
            >
              Close
            </button>
          </div>
        </Modal>
      )}

      {confirmDeleteProject && (
        <Modal title="Delete Project" onClose={() => setConfirmDeleteProject(null)}>
          <p className="confirm-text">
            Are you sure you want to delete <strong>{confirmDeleteProject.name}</strong>?
            {confirmDeleteProject.taskCount > 0 ? (
              <>
                {' '}
                This will permanently remove{' '}
                <strong>
                  {confirmDeleteProject.taskCount}{' '}
                  {confirmDeleteProject.taskCount === 1 ? 'task' : 'tasks'}
                </strong>{' '}
                belonging to this project.
              </>
            ) : (
              ' This project currently has no tasks.'
            )}
          </p>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setConfirmDeleteProject(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn-danger"
              onClick={() => {
                deleteProject(confirmDeleteProject.id)
                setConfirmDeleteProject(null)
              }}
            >
              <i className="fa-regular fa-trash-can"></i> Delete Project
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}
