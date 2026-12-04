import { useEffect, useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { AVATAR_PALETTES, WORKSPACE_THEMES } from '../data/initialData'

export default function WorkspacesView() {
  const {
    state,
    addWorkspace,
    updateWorkspace,
    deleteWorkspace,
    openWorkspaceProjects,
  } = useOrbit()

  const [search, setSearch] = useState('')
  const [viewMode, setViewMode] = useState('grid')
  const [openMenuId, setOpenMenuId] = useState(null)
  const [modalMode, setModalMode] = useState(null) // null | { type: 'create' } | { type: 'edit', workspace }
  const [confirmDeleteWs, setConfirmDeleteWs] = useState(null)

  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [themeId, setThemeId] = useState('product')
  const [selectedMemberIds, setSelectedMemberIds] = useState(['m-ts'])
  const [formError, setFormError] = useState('')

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
    setSelectedMemberIds(state.members.slice(0, 3).map((m) => m.id))
    setFormError('')
    setModalMode({ type: 'create' })
  }

  const openEditModal = (ws) => {
    setName(ws.name)
    setDescription(ws.description || '')
    setThemeId(ws.themeId || 'product')
    setSelectedMemberIds(ws.memberIds || [])
    setFormError('')
    setModalMode({ type: 'edit', workspace: ws })
    setOpenMenuId(null)
  }

  const toggleMember = (id) => {
    setSelectedMemberIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const handleSubmit = (e) => {
    e.preventDefault()
    if (!name.trim()) {
      setFormError('Workspace name is required.')
      return
    }
    if (modalMode.type === 'create') {
      addWorkspace({
        name,
        description,
        themeId,
        memberIds: selectedMemberIds,
      })
    } else if (modalMode.type === 'edit') {
      updateWorkspace(modalMode.workspace.id, {
        name: name.trim(),
        description: description.trim(),
        themeId,
        memberIds: selectedMemberIds,
      })
    }
    setModalMode(null)
  }

  const deleteTargetCounts = confirmDeleteWs ? getWorkspaceCounts(confirmDeleteWs.id) : null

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
                </div>

                <div className="workspace-card-body">
                  <h3>{ws.name}</h3>
                  {ws.description && <p className="workspace-desc-small">{ws.description}</p>}
                  <p className="workspace-details">
                    {projectCount} {projectCount === 1 ? 'project' : 'projects'} <span>•</span>{' '}
                    {wsMembers.length} {wsMembers.length === 1 ? 'member' : 'members'}
                  </p>
                </div>

                <div className="member-avatars">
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
                        onClick={() => openEditModal(ws)}
                      >
                        <i className="fa-regular fa-pen-to-square"></i>
                        <span>Edit Workspace</span>
                      </button>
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
              <div className="chip-picker">
                {state.members.map((m) => (
                  <button
                    key={m.id}
                    type="button"
                    className={`picker-chip ${selectedMemberIds.includes(m.id) ? 'selected' : ''}`}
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
                {modalMode.type === 'create' ? 'Create Workspace' : 'Save Changes'}
              </button>
            </div>
          </form>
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
