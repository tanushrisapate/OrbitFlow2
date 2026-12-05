import { useEffect, useMemo, useState } from 'react'
import Modal from '../components/Modal'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'
import { AVATAR_PALETTES } from '../data/initialData'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default function MembersView() {
  const {
    state,
    currentUserMember,
    canManageWorkspace,
    canManageAnyWorkspace,
    isAnyWorkspaceOwner,
    canManageTeamMember,
    addMember,
    updateMember,
    removeMember,
  } = useOrbit()

  const manageableWorkspaces = useMemo(
    () => state.workspaces.filter((ws) => canManageWorkspace(ws.id)),
    [canManageWorkspace, state.workspaces],
  )

  const [search, setSearch] = useState('')
  const [roleFilter, setRoleFilter] = useState('all')
  const [openMenuId, setOpenMenuId] = useState(null)
  const [modalMode, setModalMode] = useState(null)

  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('Member')
  const [workspaceIds, setWorkspaceIds] = useState(() =>
    manageableWorkspaces[0] ? [manageableWorkspaces[0].id] : [],
  )
  const [formErrors, setFormErrors] = useState({})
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

  const enrichedMembers = useMemo(() => {
    return state.members.map((m) => {
      const projectCount = state.projects.filter((p) => (p.memberIds || []).includes(m.id)).length
      const taskCount = state.tasks.filter((t) => t.assigneeId === m.id).length
      return { ...m, projectCount, taskCount }
    })
  }, [state.members, state.projects, state.tasks])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return enrichedMembers.filter((m) => {
      if (roleFilter !== 'all' && m.role !== roleFilter) return false
      if (q && !m.name.toLowerCase().includes(q) && !m.email.toLowerCase().includes(q)) {
        return false
      }
      return true
    })
  }, [enrichedMembers, roleFilter, search])

  const openAddModal = () => {
    setName('')
    setEmail('')
    setRole('Member')
    setWorkspaceIds(manageableWorkspaces[0] ? [manageableWorkspaces[0].id] : [])
    setFormErrors({})
    setModalMode({ type: 'create' })
  }

  const openEditModal = (member) => {
    setName(member.name)
    setEmail(member.email)
    setRole(member.role)
    setFormErrors({})
    setModalMode({ type: 'edit', member })
    setOpenMenuId(null)
  }

  const toggleWorkspace = (id) => {
    setWorkspaceIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id],
    )
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (submitting) return
    const cleanName = name.trim()
    const cleanEmail = email.trim()
    const errors = {}
    if (!cleanName) {
      errors.name = 'Full name is required.'
    }
    if (!cleanEmail) {
      errors.email = 'Email address is required.'
    } else if (!EMAIL_RE.test(cleanEmail)) {
      errors.email = 'Please enter a valid email address.'
    } else {
      const duplicate = state.members.some(
        (m) =>
          m.email.toLowerCase() === cleanEmail.toLowerCase() &&
          (modalMode.type === 'create' || m.id !== modalMode.member.id),
      )
      if (duplicate) {
        errors.email = 'A team member with this email already exists.'
      }
    }
    if (Object.keys(errors).length > 0) {
      setFormErrors(errors)
      return
    }

    setSubmitting(true)
    try {
      let ok = false
      if (modalMode.type === 'create') {
        ok = Boolean(await addMember({ name: cleanName, email: cleanEmail, role, workspaceIds }))
      } else if (modalMode.type === 'edit') {
        ok = Boolean(
          await updateMember(modalMode.member.id, {
            name: cleanName,
            email: cleanEmail,
            role,
          }),
        )
      }
      if (ok) {
        setModalMode(null)
      }
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div>
      <TopBar
        title="Members"
        subtitle={`Manage your ${state.members.length} team collaborators across Orbit Flow workspaces.`}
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
          aria-label="Filter by role"
          value={roleFilter}
          onChange={(e) => setRoleFilter(e.target.value)}
        >
          <option value="all">All Roles</option>
          <option value="Admin">Admins</option>
          <option value="Member">Members</option>
        </select>
      </section>

      {filtered.length === 0 ? (
        <div className="empty-box">
          <i className="fa-solid fa-users"></i>
          <h4>No team members found</h4>
          <p>Adjust your filter or invite a new member to your workspace.</p>
          <div className="empty-actions">
            {(search.trim() !== '' || roleFilter !== 'all') && (
              <button
                type="button"
                className="btn-secondary"
                onClick={() => {
                  setSearch('')
                  setRoleFilter('all')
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
                <th>Role</th>
                <th>Projects</th>
                <th>Tasks</th>
                <th>Actions</th>
              </tr>
            </thead>

            <tbody>
              {filtered.map((member) => {
                const palette =
                  AVATAR_PALETTES[(member.paletteIndex || 0) % AVATAR_PALETTES.length]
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
                      {canManageTeamMember(member.id) ? (
                        <button
                          type="button"
                          className={`role-badge ${
                            member.role === 'Admin' ? 'admin-role' : 'member-role'
                          }`}
                          style={{ border: 'none' }}
                          title="Click to toggle role"
                          onClick={() =>
                            updateMember(member.id, {
                              role: member.role === 'Admin' ? 'Member' : 'Admin',
                            })
                          }
                        >
                          {member.role}
                        </button>
                      ) : (
                        <span
                          className={`role-badge ${
                            member.role === 'Admin' ? 'admin-role' : 'member-role'
                          }`}
                        >
                          {member.role}
                        </span>
                      )}
                    </td>
                    <td style={{ fontWeight: 600 }}>{member.projectCount}</td>
                    <td style={{ fontWeight: 600 }}>{member.taskCount}</td>
                    <td
                      className="action-cell"
                      onClick={(e) => e.stopPropagation()}
                    >
                      {canManageTeamMember(member.id) ? (
                        <>
                          <button
                            type="button"
                            className="more-btn"
                            aria-label={`Actions for ${member.name}`}
                            onClick={() =>
                              setOpenMenuId((prev) => (prev === member.id ? null : member.id))
                            }
                          >
                            <i className="fa-solid fa-ellipsis-vertical"></i>
                          </button>

                          {openMenuId === member.id && (
                            <div className="popover-menu compact" style={{ right: 16 }}>
                              <button
                                type="button"
                                className="popover-item"
                                onClick={() => openEditModal(member)}
                              >
                                <i className="fa-regular fa-pen-to-square"></i>
                                <span>Edit Details</span>
                              </button>
                              <button
                                type="button"
                                className="popover-item"
                                onClick={() => {
                                  updateMember(member.id, {
                                    role: member.role === 'Admin' ? 'Member' : 'Admin',
                                  })
                                  setOpenMenuId(null)
                                }}
                              >
                                <i className="fa-solid fa-user-shield"></i>
                                <span>
                                  Make {member.role === 'Admin' ? 'Member' : 'Admin'}
                                </span>
                              </button>
                              {!isAnyWorkspaceOwner(member.id) &&
                                member.id !== currentUserMember.id && (
                                  <button
                                    type="button"
                                    className="popover-item danger"
                                    onClick={() => {
                                      setOpenMenuId(null)
                                      removeMember(member.id)
                                    }}
                                  >
                                    <i className="fa-regular fa-trash-can"></i>
                                    <span>Remove Member</span>
                                  </button>
                                )}
                            </div>
                          )}
                        </>
                      ) : (
                        <span style={{ fontSize: '0.78rem', color: '#8a948c' }}>—</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </section>
      )}

      {modalMode && (
        <Modal
          title={modalMode.type === 'create' ? 'Invite Team Member' : 'Edit Member'}
          onClose={() => setModalMode(null)}
        >
          <form onSubmit={handleSubmit} noValidate>
            <div className="form-group">
              <label htmlFor="mem-name">Full Name</label>
              <input
                id="mem-name"
                className={`form-input ${formErrors.name ? 'input-error' : ''}`}
                type="text"
                placeholder="e.g., Kabir Mehta"
                value={name}
                onChange={(e) => {
                  setName(e.target.value)
                  if (formErrors.name) setFormErrors((prev) => ({ ...prev, name: '' }))
                }}
              />
              {formErrors.name && <p className="form-error">{formErrors.name}</p>}
            </div>

            <div className="form-row-2">
              <div className="form-group">
                <label htmlFor="mem-email">Email</label>
                <input
                  id="mem-email"
                  className={`form-input ${formErrors.email ? 'input-error' : ''}`}
                  type="email"
                  placeholder="kabir@orbitflow.com"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value)
                    if (formErrors.email) setFormErrors((prev) => ({ ...prev, email: '' }))
                  }}
                />
                {formErrors.email && <p className="form-error">{formErrors.email}</p>}
              </div>

              <div className="form-group">
                <label htmlFor="mem-role">Role</label>
                <select
                  id="mem-role"
                  className="form-select"
                  value={role}
                  onChange={(e) => setRole(e.target.value)}
                >
                  <option value="Member">Member</option>
                  <option value="Admin">Admin</option>
                </select>
              </div>
            </div>

            {modalMode.type === 'create' && (
              <div className="form-group">
                <label>Assign to Workspaces</label>
                <div className="chip-picker">
                  {manageableWorkspaces.map((ws) => (
                    <button
                      key={ws.id}
                      type="button"
                      className={`picker-chip ${
                        workspaceIds.includes(ws.id) ? 'selected' : ''
                      }`}
                      onClick={() => toggleWorkspace(ws.id)}
                    >
                      <span>{ws.name}</span>
                    </button>
                  ))}
                </div>
              </div>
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
                  ? 'Saving...'
                  : modalMode.type === 'create'
                    ? 'Add Member'
                    : 'Save Changes'}
              </button>
            </div>
          </form>
        </Modal>
      )}
    </div>
  )
}
