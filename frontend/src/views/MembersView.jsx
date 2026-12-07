import { useEffect, useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { AVATAR_PALETTES } from '../data/initialData'

export default function MembersView() {
  const {
    state,
    canManageWorkspace,
    canManageAnyWorkspace,
    lookupWorkspaceMember,
    addWorkspaceMember,
    updateWorkspaceMemberRole,
    removeWorkspaceMember,
  } = useOrbit()

  const manageableWorkspaces = useMemo(
    () => state.workspaces.filter((ws) => canManageWorkspace(ws.id)),
    [canManageWorkspace, state.workspaces],
  )

  const [search, setSearch] = useState('')
  const [workspaceFilter, setWorkspaceFilter] = useState('all')
  const [openMenuId, setOpenMenuId] = useState(null)
  const [showAddModal, setShowAddModal] = useState(false)

  const [targetWorkspaceId, setTargetWorkspaceId] = useState(
    () => manageableWorkspaces[0]?.id || '',
  )
  const [lookupEmail, setLookupEmail] = useState('')
  const [lookupResult, setLookupResult] = useState(null)
  const [lookupError, setLookupError] = useState('')
  const [lookupBusy, setLookupBusy] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!openMenuId) return
    const handleOutside = (e) => {
      if (!e.target.closest?.('.action-cell')) {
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

  const selectedWorkspace = useMemo(
    () => state.workspaces.find((ws) => ws.id === workspaceFilter) || null,
    [state.workspaces, workspaceFilter],
  )

  const workspaceRoleByMemberId = useMemo(() => {
    if (!selectedWorkspace) return {}
    const roster = state.workspaceMembersByWsId?.[selectedWorkspace.id] || []
    const map = {}
    roster.forEach((entry) => {
      map[entry.memberId] =
        selectedWorkspace.ownerId === entry.memberId ? 'Owner' : entry.role || 'Member'
    })
    ;(selectedWorkspace.memberIds || []).forEach((mid) => {
      if (!map[mid]) {
        map[mid] = selectedWorkspace.ownerId === mid ? 'Owner' : 'Member'
      }
    })
    return map
  }, [selectedWorkspace, state.workspaceMembersByWsId])

  const enrichedMembers = useMemo(() => {
    return state.members.map((m) => {
      const workspaces = state.workspaces.filter((ws) => (ws.memberIds || []).includes(m.id))
      const projectCount = state.projects.filter(
        (p) =>
          (p.memberIds || []).includes(m.id) &&
          (workspaceFilter === 'all' || p.workspaceId === workspaceFilter),
      ).length
      const taskCount = state.tasks.filter((t) => {
        if (t.assigneeId !== m.id) return false
        if (workspaceFilter === 'all') return true
        const proj = state.projects.find((p) => p.id === t.projectId)
        return proj?.workspaceId === workspaceFilter
      }).length
      return {
        ...m,
        workspaces,
        workspaceRole: selectedWorkspace ? workspaceRoleByMemberId[m.id] || null : null,
        projectCount,
        taskCount,
      }
    })
  }, [
    selectedWorkspace,
    state.members,
    state.projects,
    state.tasks,
    state.workspaces,
    workspaceFilter,
    workspaceRoleByMemberId,
  ])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return enrichedMembers.filter((m) => {
      if (workspaceFilter !== 'all' && !m.workspaceRole) {
        return false
      }
      if (q && !m.name.toLowerCase().includes(q) && !m.email.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [enrichedMembers, search, workspaceFilter])

  const openAddModal = () => {
    const preferredWs =
      workspaceFilter !== 'all' && canManageWorkspace(workspaceFilter)
        ? workspaceFilter
        : manageableWorkspaces[0]?.id || ''
    setTargetWorkspaceId(preferredWs)
    setLookupEmail('')
    setLookupResult(null)
    setLookupError('')
    setShowAddModal(true)
  }

  const handleLookupSubmit = async (e) => {
    e.preventDefault()
    const cleanEmail = lookupEmail.trim()
    if (!targetWorkspaceId || !cleanEmail) return
    setLookupBusy(true)
    setLookupError('')
    setLookupResult(null)
    try {
      const res = await lookupWorkspaceMember(targetWorkspaceId, cleanEmail)
      setLookupResult(res)
    } catch (err) {
      setLookupError(err?.message || 'Unable to verify OrbitFlow account right now.')
    } finally {
      setLookupBusy(false)
    }
  }

  const handleConfirmAdd = async () => {
    if (!targetWorkspaceId || !lookupResult?.found || lookupResult.alreadyMember) return
    setSubmitting(true)
    try {
      await addWorkspaceMember(targetWorkspaceId, {
        email: lookupResult.email,
        role: 'Member',
      })
      setShowAddModal(false)
    } catch {
      // toast handled in context
    } finally {
      setSubmitting(false)
    }
  }

  const canManageSelectedWs = selectedWorkspace ? canManageWorkspace(selectedWorkspace.id) : false

  return (
    <div>
      <TopBar
        title="Members"
        subtitle={`Collaborators across your ${state.workspaces.length} accessible workspaces.`}
        rightSlot={
          canManageAnyWorkspace ? (
            <button type="button" className="btn-primary" onClick={openAddModal}>
              <i className="fa-solid fa-plus"></i>
              Add Member
            </button>
          ) : (
            <span className="permission-note">
              <i className="fa-solid fa-lock"></i> Member view-only
            </span>
          )
        }
      />

      <section className="toolbar-row">
        <div className="search-box">
          <i className="fa-solid fa-magnifying-glass"></i>
          <input
            type="search"
            placeholder="Search members by name or email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <select
          className="select-control"
          aria-label="Filter by workspace"
          value={workspaceFilter}
          onChange={(e) => setWorkspaceFilter(e.target.value)}
        >
          <option value="all">All Workspaces</option>
          {state.workspaces.map((ws) => (
            <option key={ws.id} value={ws.id}>
              {ws.name}
            </option>
          ))}
        </select>
      </section>

      {filtered.length === 0 ? (
        <div className="empty-box">
          <i className="fa-solid fa-users"></i>
          <h4>No team members found</h4>
          <p>
            {canManageAnyWorkspace
              ? 'Adjust your filter or add a registered OrbitFlow user to a workspace.'
              : 'Adjust your search or workspace filter.'}
          </p>
          <div className="empty-actions">
            {(search.trim() !== '' || workspaceFilter !== 'all') && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  setSearch('')
                  setWorkspaceFilter('all')
                }}
              >
                Clear Filters
              </button>
            )}
            {canManageAnyWorkspace && (
              <button type="button" className="btn-primary" onClick={openAddModal}>
                <i className="fa-solid fa-plus"></i> Add Member
              </button>
            )}
          </div>
        </div>
      ) : (
        <section className="members-table-wrapper">
          <table className="members-table">
            <thead>
              <tr>
                <th className="member-heading">Member</th>
                <th>{selectedWorkspace ? 'Workspace Role' : 'Workspaces'}</th>
                <th>Projects</th>
                <th>Tasks</th>
                {selectedWorkspace && canManageSelectedWs && <th>Actions</th>}
              </tr>
            </thead>

            <tbody>
              {filtered.map((member) => {
                const palette =
                  AVATAR_PALETTES[(member.paletteIndex || 0) % AVATAR_PALETTES.length]
                const isWsOwner =
                  selectedWorkspace &&
                  (selectedWorkspace.ownerId === member.id || member.workspaceRole === 'Owner')
                return (
                  <tr key={member.id}>
                    <td className="member-cell">
                      <div className="member-info">
                        <div
                          className="member-avatar"
                          style={{ background: palette.bg, color: palette.color }}
                        >
                          {member.initials}
                        </div>
                        <div>
                          <h3>{member.name}</h3>
                          <p>{member.email}</p>
                        </div>
                      </div>
                    </td>
                    <td>
                      {selectedWorkspace ? (
                        canManageSelectedWs && !isWsOwner ? (
                          <select
                            className="select-control"
                            aria-label={`Workspace role for ${member.name}`}
                            value={member.workspaceRole || 'Member'}
                            onChange={(e) =>
                              updateWorkspaceMemberRole(
                                selectedWorkspace.id,
                                member.id,
                                e.target.value,
                              )
                            }
                          >
                            <option value="Member">Member</option>
                            <option value="Admin">Admin</option>
                          </select>
                        ) : (
                          <span
                            className={`role-pill-sm ${(
                              member.workspaceRole || 'Member'
                            ).toLowerCase()}`}
                          >
                            {member.workspaceRole || 'Member'}
                          </span>
                        )
                      ) : member.workspaces.length > 0 ? (
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
                          {member.workspaces.map((ws) => (
                            <span key={ws.id} className="workspace-chip">
                              {ws.name}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span style={{ fontSize: '0.78rem', color: '#8a948c' }}>—</span>
                      )}
                    </td>
                    <td style={{ fontWeight: 600 }}>{member.projectCount}</td>
                    <td style={{ fontWeight: 600 }}>{member.taskCount}</td>
                    {selectedWorkspace && canManageSelectedWs && (
                      <td className="action-cell" onClick={(e) => e.stopPropagation()}>
                        {!isWsOwner ? (
                          <button
                            type="button"
                            className="btn-secondary"
                            style={{ padding: '6px 10px', fontSize: '0.78rem' }}
                            onClick={() => removeWorkspaceMember(selectedWorkspace.id, member.id)}
                          >
                            Remove
                          </button>
                        ) : (
                          <span style={{ fontSize: '0.78rem', color: '#8a948c' }}>Owner</span>
                        )}
                      </td>
                    )}
                  </tr>
                )
              })}
            </tbody>
          </table>
        </section>
      )}

      {showAddModal && (
        <Modal title="Add Member to Workspace" onClose={() => setShowAddModal(false)}>
          <div className="form-group">
            <label htmlFor="mem-ws-select">Workspace</label>
            <select
              id="mem-ws-select"
              className="form-select"
              value={targetWorkspaceId}
              onChange={(e) => {
                setTargetWorkspaceId(e.target.value)
                setLookupResult(null)
                setLookupError('')
              }}
            >
              {manageableWorkspaces.map((ws) => (
                <option key={ws.id} value={ws.id}>
                  {ws.name}
                </option>
              ))}
            </select>
          </div>

          <form onSubmit={handleLookupSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="mem-lookup-email">Registered Account Email</label>
              <div className="ws-invite-row">
                <input
                  id="mem-lookup-email"
                  className="form-input"
                  type="email"
                  placeholder="teammate@example.com"
                  value={lookupEmail}
                  disabled={lookupBusy || submitting}
                  onChange={(e) => {
                    setLookupEmail(e.target.value)
                    if (lookupResult) setLookupResult(null)
                    if (lookupError) setLookupError('')
                  }}
                />
                <button
                  type="submit"
                  className="btn-primary"
                  disabled={!lookupEmail.trim() || !targetWorkspaceId || lookupBusy || submitting}
                >
                  {lookupBusy ? 'Checking...' : 'Find User'}
                </button>
              </div>
            </div>
          </form>

          {lookupError && <p className="form-error">{lookupError}</p>}

          {lookupResult && !lookupResult.found && (
            <div className="readonly-banner" role="status">
              <i className="fa-solid fa-circle-info"></i>
              <span>{lookupResult.message}</span>
            </div>
          )}

          {lookupResult && lookupResult.found && (
            <div className="ws-member-row" style={{ marginBottom: 14 }}>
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
                  <span>{lookupResult.email} • Default role: Member</span>
                </div>
              </div>
              <div className="ws-member-actions">
                {lookupResult.alreadyMember ? (
                  <span className="role-pill-sm member">Already a member</span>
                ) : (
                  <button
                    type="button"
                    className="btn-primary"
                    disabled={submitting}
                    onClick={handleConfirmAdd}
                  >
                    {submitting ? 'Adding...' : 'Add Member'}
                  </button>
                )}
              </div>
            </div>
          )}

          <div className="modal-footer">
            <button
              type="button"
              className="btn-secondary"
              disabled={submitting}
              onClick={() => setShowAddModal(false)}
            >
              Close
            </button>
          </div>
        </Modal>
      )}
    </div>
  )
}
