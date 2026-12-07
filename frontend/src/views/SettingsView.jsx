import { useState } from 'react'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default function SettingsView() {
  const {
    state,
    currentUserMember,
    isAnyWorkspaceOwner,
    updateSettings,
    resetDemoData,
  } = useOrbit()
  const [draft, setDraft] = useState({})
  const [errors, setErrors] = useState({})

  const canResetDemo =
    import.meta.env.DEV && isAnyWorkspaceOwner(currentUserMember.id)
  const hasMembershipContext = state.workspaces.length > 0

  const userName = draft.userName ?? state.settings.userName
  const userEmail = draft.userEmail ?? state.settings.userEmail
  const userRole =
    draft.userRole ??
    (state.settings.userRole &&
    state.settings.userRole !== 'Workspace Owner' &&
    state.settings.userRole !== 'Admin'
      ? state.settings.userRole
      : '')

  const handleReset = () => {
    resetDemoData()
    setDraft({})
    setErrors({})
  }

  const handleProfileSave = (e) => {
    e.preventDefault()
    const nextErrors = {}
    if (!userName.trim()) {
      nextErrors.userName = 'Display name is required.'
    }
    if (!userEmail.trim()) {
      nextErrors.userEmail = 'Email address is required.'
    } else if (!EMAIL_RE.test(userEmail.trim())) {
      nextErrors.userEmail = 'Please enter a valid email address.'
    }
    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors)
      return
    }
    setErrors({})
    updateSettings({
      userName: userName.trim(),
      userEmail: userEmail.trim(),
      ...(userRole.trim() ? { userRole: userRole.trim() } : { userRole: 'Member' }),
    })
    setDraft({})
  }

  return (
    <div>
      <TopBar
        title="Settings"
        subtitle="Customize your Orbit Flow profile, task board defaults, and demo state."
      />

      <section className="settings-grid">
        <div className="panel">
          <h3>Profile Information</h3>
          <form onSubmit={handleProfileSave} noValidate>
            <div className="form-group">
              <label htmlFor="set-name">Display Name</label>
              <input
                id="set-name"
                className={`form-input ${errors.userName ? 'input-error' : ''}`}
                type="text"
                value={userName}
                onChange={(e) => {
                  setDraft((prev) => ({ ...prev, userName: e.target.value }))
                  if (errors.userName) setErrors((prev) => ({ ...prev, userName: '' }))
                }}
              />
              {errors.userName && <p className="form-error">{errors.userName}</p>}
            </div>

            <div className="form-group">
              <label htmlFor="set-email">Email Address</label>
              <input
                id="set-email"
                className={`form-input ${errors.userEmail ? 'input-error' : ''}`}
                type="email"
                value={userEmail}
                onChange={(e) => {
                  setDraft((prev) => ({ ...prev, userEmail: e.target.value }))
                  if (errors.userEmail) setErrors((prev) => ({ ...prev, userEmail: '' }))
                }}
              />
              {errors.userEmail && <p className="form-error">{errors.userEmail}</p>}
            </div>

            {hasMembershipContext && (
              <div className="form-group">
                <label>Account Membership</label>
                <div>
                  <span className="role-pill-sm member">Member</span>
                </div>
              </div>
            )}

            <div className="form-group">
              <label htmlFor="set-role">Display Title</label>
              <input
                id="set-role"
                className="form-input"
                type="text"
                placeholder="e.g., Member or Software Engineer"
                value={userRole}
                onChange={(e) => setDraft((prev) => ({ ...prev, userRole: e.target.value }))}
              />
            </div>

            <button type="submit" className="btn-primary">
              Save Profile
            </button>
          </form>
        </div>

        <div className="panel">
          <h3>Workspace Preferences</h3>

          <div className="toggle-row">
            <div>
              <h4>Default Tasks View</h4>
              <p>Choose whether Tasks opens as a Kanban board or List table.</p>
            </div>
            <select
              className="select-control"
              aria-label="Default task view"
              value={state.settings.defaultView}
              onChange={(e) => updateSettings({ defaultView: e.target.value })}
            >
              <option value="kanban">Kanban</option>
              <option value="list">List</option>
            </select>
          </div>

          <div className="toggle-row">
            <div>
              <h4>Toast Feedback</h4>
              <p>Show confirmation popups when tasks or projects change.</p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={state.settings.showToasts}
              className={`switch-btn ${state.settings.showToasts ? 'on' : ''}`}
              onClick={() => updateSettings({ showToasts: !state.settings.showToasts })}
            />
          </div>

          {canResetDemo && (
            <div className="toggle-row" style={{ marginTop: 12 }}>
              <div>
                <h4>Reset Interactive Demo Data</h4>
                <p>Restore your default workspaces, projects, tasks, and preferences.</p>
              </div>
              <button type="button" className="btn-secondary" onClick={handleReset}>
                <i className="fa-solid fa-rotate-left"></i> Reset
              </button>
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
