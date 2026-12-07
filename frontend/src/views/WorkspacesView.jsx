import { useEffect, useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { AVATAR_PALETTES, WORKSPACE_THEMES } from '../data/initialData'

export default function WorkspacesView() {
  const {
    state,
    currentUserMember,
    getWorkspaceRole,
    canManageWorkspace,
    canDeleteWorkspace,
    refreshWorkspaceMembers,
    lookupWorkspaceMember,
    addWorkspaceMember,
    updateWorkspaceMemberRole,
    removeWorkspaceMember,
    addWorkspace,
    updateWorkspace,
    deleteWorkspace,
    openWorkspaceProjects,
  } = useOrbit()

  const [search, setSearch] = useState('')
  const [viewMode, setViewMode] = useState('grid')
  const [openMenuId, setOpenMenuId] = useState(null)
  const [modalMode, setModalMode] = useState(null) // null | { type: 'create' } | { type: 'edit', workspace }
  const [membersModalWsId, setMembersModalWsId] = useState(null)
  const [lookupEmail, setLookupEmail] = useState('')
  const [lookupResult, setLookupResult] = useState(null)
  const [lookupError, setLookupError] = useState('')
  const [lookupBusy, setLookupBusy] = useState(false)
  const [memberActionBusy, setMemberActionBusy] = useState(false)
  const [confirmDeleteWs, setConfirmDeleteWs] = useState(null)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [themeId, setThemeId] = useState('product')
  const [selectedMemberIds, setSelectedMemberIds] = useState(() =>
    currentUserMember?.id ? [currentUserMember.id] : [],
  )
  const [formError, setFormError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!openMenuId) return
    const handleOutside = (e) => {
      if (!e.target.closest?.('.workspace-card-actions')) {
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

  const memberMap = useMemo(
    () => Object.fromEntries(state.members.map((m) => [m.id, m])),
    [state.members],
  )

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return state.workspaces
    return state.workspaces.filter(
      (ws) =>
        ws.name.toLowerCase().includes(q) ||
        (ws.description || '').toLowerCase().includes(q),
    )
  }, [search, state.workspaces])

  const membersModalWs = useMemo(
    () => state.workspaces.find((w) => w.id === membersModalWsId) || null,
    [membersModalWsId, state.workspaces],
  )

  const activeRoster = useMemo(() => {
    if (!membersModalWs) return []
    const fromApi = state.workspaceMembersByWsId?.[membersModalWs.id]
    if (fromApi && fromApi.length > 0) return fromApi
    return (membersModalWs.memberIds || [])
      .map((id) => memberMap[id])
      .filter(Boolean)
      .map((m) => ({
        workspaceId: membersModalWs.id,
        memberId: m.id,
        role: membersModalWs.ownerId === m.id ? 'Owner' : m.role || 'Member',
        name: m.name,
        initials: m.initials,
        email: m.email,
        paletteIndex: m.paletteIndex,
      }))
  }, [memberMap, membersModalWs, state.workspaceMembersByWsId])

  const getWorkspaceCounts = (wsId) => {
    const wsProjects = state.projects.filter((p) => p.workspaceId === wsId)
    const wsProjectIds = new Set(wsProjects.map((p) => p.id))
    const wsTaskCount = state.tasks.filter((t) => wsProjectIds.has(t.projectId)).length
    return { projectCount: wsProjects.length, taskCount: wsTaskCount }
  }

  const openCreateModal = () => {
    setName('')
    setDescription('')
    setThemeId('product')
    setSelectedMemberIds(currentUserMember?.id ? [currentUserMember.id] : [])
    setFormError('')
    setSubmitting(false)
    setModalMode({ type: 'create' })
  }

  const openEditModal = (ws) => {
    setName(ws.name)
    setDescription(ws.description || '')
    setThemeId(ws.themeId || 'product')
    setSelectedMemberIds(
      ws.memberIds?.length ? ws.memberIds : currentUserMember?.id ? [currentUserMember.id] : [],
    )
    setFormError('')
    setSubmitting(false)
    setModalMode({ type: 'edit', workspace: ws })
    setOpenMenuId(null)
  }

  const openMembersModal = (ws) => {
    setOpenMenuId(null)
    setLookupEmail('')
    setLookupResult(null)
    setLookupError('')
    setMembersModalWsId(ws.id)
    refreshWorkspaceMembers(ws.id)
  }

  const toggleMember = (id) => {
    const isLockedOwner =
      (modalMode?.type === 'edit' && modalMode.workspace.ownerId === id) ||
      (modalMode?.type === 'create' && currentUserMember?.id === id)
    if (isLockedOwner) {
      return
    }
    setSelectedMemberIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (submitting) return
    const cleanName = name.trim()
    if (!cleanName) {
      setFormError('Workspace name is required.')
      return
    }
    setFormError('')
    setSubmitting(true)
    try {
      if (modalMode.type === 'create') {
        await addWorkspace({
          name: cleanName,
          description,
          themeId,
          memberIds: selectedMemberIds,
        })
      } else if (modalMode.type === 'edit') {
        await updateWorkspace(modalMode.workspace.id, {
          name: cleanName,
          description: description.trim(),
          themeId,
          memberIds: selectedMemberIds,
        })
      }
      setModalMode(null)
    } catch (err) {
      setFormError(err?.message || 'Failed to save workspace.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleEmailLookupSubmit = async (e) => {
    e.preventDefault()
    const cleanEmail = lookupEmail.trim()
    if (!membersModalWs || !cleanEmail) return
    setLookupBusy(true)
    setLookupError('')
    setLookupResult(null)
    try {
      const res = await lookupWorkspaceMember(membersModalWs.id, cleanEmail)
      setLookupResult(res)
    } catch (err) {
      setLookupError(err?.message || 'Unable to check OrbitFlow account right now.')
    } finally {
      setLookupBusy(false)
    }
  }

  const handleConfirmAddMember = async () => {
    if (!membersModalWs || !lookupResult?.found || lookupResult.alreadyMember) return
    setMemberActionBusy(true)
    try {
      await addWorkspaceMember(membersModalWs.id, {
        email: lookupResult.email,
        role: 'Member',
      })
      setLookupEmail('')
      setLookupResult(null)
      setLookupError('')
    } catch {
      // toast already handled in context
    } finally {
      setMemberActionBusy(false)
    }
  }

  const deleteTargetCounts = confirmDeleteWs ? getWorkspaceCounts(confirmDeleteWs.id) : null
  const canManageModalWs = membersModalWs ? canManageWorkspace(membersModalWs.id) : false

  return (
    <div>
      <TopBar
        title="Workspaces"
        subtitle="Create and manage your team workspaces. Click any card to inspect its projects."
        rightSlot={
          <button type="button" className="btn-primary" onClick={openCreateModal}>
            <i className="fa-solid fa-plus"></i>
            New Workspace
          </button>
        }
      />

      <section className="toolbar-row">
        <div className="search-box">
          <i className="fa-solid fa-magnifying-glass"></i>
          <input
            type="search"
            placeholder="Search workspaces by name or description..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="view-options" aria-label="Workspace layout">
          <button
            type="button"
            className={`view-btn ${viewMode === 'grid' ? 'active' : ''}`}
            aria-label="Grid view"
            onClick={() => setViewMode('grid')}
          >
            <i className="fa-solid fa-border-all"></i>
          </button>
          <button
            type="button"
            className={`view-btn ${viewMode === 'list' ? 'active' : ''}`}
            aria-label="List view"
            onClick={() => setViewMode('list')}
          >
            <i className="fa-solid fa-list"></i>
          </button>
        </div>
      </section>

      {filtered.length === 0 ? (
        <div className="empty-box">
          <i className="fa-solid fa-table-cells-large"></i>
          <h4>{state.workspaces.length === 0 ? 'No workspaces yet' : 'No matching workspaces'}</h4>
          <p>
            {state.workspaces.length === 0
              ? 'Create your first workspace to organize projects and team members.'
              : 'Try a different search term or create a new workspace.'}
          </p>
          <div className="empty-actions">
            {search.trim() && (
              <button type="button" className="btn-secondary" onClick={() => setSearch('')}>
                Clear Search
              </button>
            )}
            <button type="button" className="btn-primary" onClick={openCreateModal}>
              <i className="fa-solid fa-plus"></i> Create Workspace
            </button>
          </div>
        </div>
      ) : (
        <section className={`workspace-grid ${viewMode === 'list' ? 'list-layout' : ''}`}>
          {filtered.map((ws) => {
            const theme =
              WORKSPACE_THEMES.find((t) => t.id === ws.themeId) || WORKSPACE_THEMES[0]
            const projectCount = state.projects.filter((p) => p.workspaceId === ws.id).length
            const wsMembers = (ws.memberIds || []).map((id) => memberMap[id]).filter(Boolean)
            const visibleMembers = wsMembers.slice(0, 3)
            const extraCount = wsMembers.length - visibleMembers.length
            const myRole = getWorkspaceRole(ws.id)
            const canEditWs = canManageWorkspace(ws.id)
            const canDelWs = canDeleteWorkspace(ws.id)

            return (
              <div
                key={ws.id}
                className={`workspace-card ${openMenuId === ws.id ? 'menu-open' : ''}`}
                onClick={() => openWorkspaceProjects(ws.id)}
              >
                <div className="card-top">
                  <div
                    className="workspace-icon"
                    style={{ background: theme.bg, color: theme.color }}
                  >
                    <i className={theme.icon}></i>
                  </div>
                  {myRole && (
                    <span className={`role-pill-sm ${myRole.toLowerCase()}`}>{myRole}</span>
                  )}
                </div>

                <div className="workspace-card-body">
                  <h3>{ws.name}</h3>
                  {ws.description && <p className="workspace-desc-small">{ws.description}</p>}
                  <p className="workspace-details">
                    {projectCount} {projectCount === 1 ? 'project' : 'projects'} <span>•</span>{' '}
                    {wsMembers.length} {wsMembers.length === 1 ? 'member' : 'members'}
                  </p>
                </div>

                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 10,
                    marginTop: 'auto',
                  }}
                >
                  <div className="member-avatars" style={{ marginTop: 0 }}>
                    {visibleMembers.map((member) => {
                      const palette =
                        AVATAR_PALETTES[member.paletteIndex % AVATAR_PALETTES.length]
                      return (
                        <span
                          key={member.id}
                          className="avatar-pill"
                          style={{ background: palette.bg, color: palette.color }}
                          title={member.name}
                        >
                          {member.initials}
                        </span>
                      )
                    })}
                    {extraCount > 0 && <span className="extra-members">+{extraCount}</span>}
                  </div>

                  <button
                    type="button"
                    className="btn-secondary"
                    style={{ padding: '6px 10px', fontSize: '0.78rem' }}
                    onClick={(e) => {
                      e.stopPropagation()
                      openMembersModal(ws)
                    }}
                  >
                    <i className="fa-solid fa-users"></i>{' '}
                    {canEditWs ? 'Add Member' : 'Members'}
                  </button>
                </div>

                <div
                  className="workspace-card-actions"
                  onClick={(e) => e.stopPropagation()}
                >
                  <button
                    type="button"
                    className="more-btn"
                    aria-label={`Options for ${ws.name}`}
                    onClick={() => setOpenMenuId((prev) => (prev === ws.id ? null : ws.id))}
                  >
                    <i className="fa-solid fa-ellipsis-vertical"></i>
                  </button>

                  {openMenuId === ws.id && (
                    <div className="popover-menu compact">
                      <button
                        type="button"
                        className="popover-item"
                        onClick={() => {
                          setOpenMenuId(null)
                          openWorkspaceProjects(ws.id)
                        }}
                      >
                        <i className="fa-regular fa-folder-open"></i>
                        <span>Open Projects</span>
                      </button>
                      <button
                        type="button"
                        className="popover-item"
                        onClick={() => openMembersModal(ws)}
                      >
                        <i className="fa-solid fa-users"></i>
                        <span>{canEditWs ? 'Manage Members' : 'View Members'}</span>
                      </button>
                      {canEditWs && (
                        <button
                          type="button"
                          className="popover-item"
                          onClick={() => openEditModal(ws)}
                        >
                          <i className="fa-regular fa-pen-to-square"></i>
                          <span>Edit Workspace</span>
                        </button>
                      )}
                      {canDelWs && (
                        <button
                          type="button"
                          className="popover-item danger"
                          onClick={() => {
                            setOpenMenuId(null)
                            setConfirmDeleteWs(ws)
                          }}
                        >
                          <i className="fa-regular fa-trash-can"></i>
                          <span>Delete Workspace</span>
                        </button>
                      )}
                    </div>
                  )}
                </div>
              </div>
            )
          })}
        </section>
      )}

      {modalMode && (
        <Modal
          title={modalMode.type === 'create' ? 'Create New Workspace' : 'Edit Workspace'}
          onClose={() => setModalMode(null)}
        >
          <form onSubmit={handleSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="ws-name">Workspace Name</label>
              <input
                id="ws-name"
                className={`form-input ${formError ? 'input-error' : ''}`}
                type="text"
                placeholder="e.g., Design Systems"
                value={name}
                onChange={(e) => {
                  setName(e.target.value)
                  if (formError) setFormError('')
                }}
              />
              {formError && <p className="form-error">{formError}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="ws-desc">Description</label>
              <textarea
                id="ws-desc"
                className="form-textarea"
                rows={2}
                placeholder="What does this team focus on?"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label>Icon &amp; Theme</label>
              <div className="chip-picker">
                {WORKSPACE_THEMES.map((theme) => (
                  <button
                    key={theme.id}
                    type="button"
                    className={`picker-chip ${themeId === theme.id ? 'selected' : ''}`}
                    onClick={() => setThemeId(theme.id)}
                  >
                    <i className={theme.icon} style={{ color: theme.color }}></i>
                    <span>{theme.label}</span>
                  </button>
                ))}
              </div>
            </div>

            <div className="form-group">
              <label>Members</label>
              {modalMode.type === 'create' ? (
                <p style={{ margin: 0, fontSize: 13, color: 'var(--text-secondary)' }}>
                  You will become the workspace Owner. After creating the workspace, use Add Member to add existing OrbitFlow users by email.
                </p>
              ) : (
                <div className="chip-picker">
                  {state.members
                    .filter((m) => modalMode.workspace.memberIds?.includes(m.id))
                    .map((m) => {
                      const isOwnerChip = modalMode.workspace.ownerId === m.id
                      return (
                        <button
                          key={m.id}
                          type="button"
                          disabled={isOwnerChip}
                          className={`picker-chip ${selectedMemberIds.includes(m.id) ? 'selected' : ''}`}
                          onClick={() => toggleMember(m.id)}
                          title={isOwnerChip ? 'Workspace owner cannot be removed' : m.name}
                        >
                          <span>
                            {m.name}
                            {isOwnerChip ? ' (Owner)' : ''}
                          </span>
                        </button>
                      )
                    })}
                </div>
              )}
            </div>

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
                    ? 'Create Workspace'
                    : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}

      {membersModalWs && (
        <Modal
          title={`Members • ${membersModalWs.name}`}
          wide
          onClose={() => setMembersModalWsId(null)}
        >
          <div className="ws-members-list">
            {activeRoster.map((entry) => {
              const palette =
                AVATAR_PALETTES[(entry.paletteIndex || 0) % AVATAR_PALETTES.length]
              const isOwner = entry.role === 'Owner' || membersModalWs.ownerId === entry.memberId
              return (
                <div key={entry.memberId} className="ws-member-row">
                  <div className="ws-member-info">
                    <span
                      className="avatar-pill"
                      style={{ background: palette.bg, color: palette.color }}
                    >
                      {entry.initials}
                    </span>
                    <div>
                      <strong>{entry.name}</strong>
                      <span>{entry.email}</span>
                    </div>
                  </div>
                  <div className="ws-member-actions">
                    {isOwner ? (
                      <span className="role-pill-sm owner">Owner</span>
                    ) : canManageModalWs ? (
                      <>
                        <select
                          className="select-control"
                          aria-label={`Workspace role for ${entry.name}`}
                          value={entry.role}
                          onChange={(e) =>
                            updateWorkspaceMemberRole(
                              membersModalWs.id,
                              entry.memberId,
                              e.target.value,
                            )
                          }
                        >
                          <option value="Member">Member</option>
                          <option value="Admin">Admin</option>
                        </select>
                        <button
                          type="button"
                          className="btn-secondary"
                          title="Remove from workspace"
                          onClick={() =>
                            removeWorkspaceMember(membersModalWs.id, entry.memberId)
                          }
                        >
                          <i className="fa-regular fa-trash-can"></i>
                        </button>
                      </>
                    ) : (
                      <span className={`role-pill-sm ${entry.role.toLowerCase()}`}>
                        {entry.role}
                      </span>
                    )}
                  </div>
                </div>
              )
            })}
          </div>

          {canManageModalWs && (
            <div
              style={{
                marginTop: 14,
                paddingTop: 12,
                borderTop: '1px solid var(--border-color, #e3e8e4)',
              }}
            >
              <form onSubmit={handleEmailLookupSubmit}>
                <div className="form-group" style={{ marginBottom: 10 }}>
                  <label htmlFor="ws-add-member-email">Add Member by Registered Email</label>
                  <div className="ws-invite-row">
                    <input
                      id="ws-add-member-email"
                      type="email"
                      className="form-input"
                      placeholder="teammate@example.com"
                      value={lookupEmail}
                      disabled={lookupBusy || memberActionBusy}
                      onChange={(e) => {
                        setLookupEmail(e.target.value)
                        if (lookupResult) setLookupResult(null)
                        if (lookupError) setLookupError('')
                      }}
                    />
                    <button
                      type="submit"
                      className="btn-primary"
                      disabled={!lookupEmail.trim() || lookupBusy || memberActionBusy}
                    >
                      <i className="fa-solid fa-magnifying-glass" aria-hidden="true"></i>{' '}
                      {lookupBusy ? 'Checking...' : 'Add Member'}
                    </button>
                  </div>
                </div>
              </form>

              {lookupError && <p className="form-error">{lookupError}</p>}

              {lookupResult && !lookupResult.found && (
                <div className="readonly-banner" role="status" style={{ marginTop: 8, marginBottom: 0 }}>
                  <i className="fa-solid fa-circle-info"></i>
                  <span>{lookupResult.message}</span>
                </div>
              )}

              {lookupResult && lookupResult.found && (
                <div className="ws-member-row" style={{ marginTop: 8 }}>
                  <div className="ws-member-info">
                    <span
                      className="avatar-pill"
                      style={{
                        background:
                          AVATAR_PALETTES[
                            (lookupResult.paletteIndex || 0) % AVATAR_PALETTES.length
                          ].bg,
                        color:
                          AVATAR_PALETTES[
                            (lookupResult.paletteIndex || 0) % AVATAR_PALETTES.length
                          ].color,
                      }}
                    >
                      {lookupResult.initials}
                    </span>
                    <div>
                      <strong>{lookupResult.name}</strong>
                      <span>
                        {lookupResult.email} • Default role: Member
                      </span>
                    </div>
                  </div>
                  <div className="ws-member-actions">
                    {lookupResult.alreadyMember ? (
                      <span className="role-pill-sm member">Already a member</span>
                    ) : (
                      <button
                        type="button"
                        className="btn-primary"
                        disabled={memberActionBusy}
                        onClick={handleConfirmAddMember}
                      >
                        <i className="fa-solid fa-user-plus" aria-hidden="true"></i>{' '}
                        {memberActionBusy ? 'Adding...' : 'Confirm Add'}
                      </button>
                    )}
                  </div>
                </div>
              )}

              <div className="modal-footer" style={{ marginTop: 14 }}>
                <button
                  type="button"
                  className="btn-secondary"
                  onClick={() => setMembersModalWsId(null)}
                >
                  Close
                </button>
              </div>
            </div>
          )}
          {!canManageModalWs && (
            <div className="modal-footer">
              <button
                type="button"
                className="btn-secondary"
                onClick={() => setMembersModalWsId(null)}
              >
                Close
              </button>
            </div>
          )}
        </Modal>
      )}

      {confirmDeleteWs && deleteTargetCounts && (
        <Modal title="Delete Workspace" onClose={() => setConfirmDeleteWs(null)}>
          <p className="confirm-text">
            Are you sure you want to delete <strong>{confirmDeleteWs.name}</strong>?
            {deleteTargetCounts.projectCount > 0 || deleteTargetCounts.taskCount > 0 ? (
              <>
                {' '}
                This will permanently remove{' '}
                <strong>
                  {deleteTargetCounts.projectCount}{' '}
                  {deleteTargetCounts.projectCount === 1 ? 'project' : 'projects'}
                </strong>{' '}
                and{' '}
                <strong>
                  {deleteTargetCounts.taskCount}{' '}
                  {deleteTargetCounts.taskCount === 1 ? 'task' : 'tasks'}
                </strong>{' '}
                associated with it.
              </>
            ) : (
              ' This workspace currently has no projects or tasks.'
            )}
          </p>
          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              onClick={() => setConfirmDeleteWs(null)}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn-danger"
              onClick={() => {
                deleteWorkspace(confirmDeleteWs.id)
                setConfirmDeleteWs(null)
              }}
            >
              <i className="fa-regular fa-trash-can"></i> Delete Workspace
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}
