import { useState } from 'react'
import TopBar from '../components/TopBar'
import { useOrbit } from '../context/useOrbit'

export default function SettingsView() {
  const { state, updateSettings, resetDemoData } = useOrbit()
  const [userName, setUserName] = useState(state.settings.userName)
  const [userEmail, setUserEmail] = useState(state.settings.userEmail)
  const [userRole, setUserRole] = useState(state.settings.userRole)

  const handleReset = () => {
    resetDemoData()
    setUserName('Tanushri Sapate')
    setUserEmail('tanushri@orbitflow.com')
    setUserRole('Workspace Owner')
  }

  const handleProfileSave = (e) => {
    e.preventDefault()
    if (!userName.trim() || !userEmail.trim()) return
    updateSettings({
      userName: userName.trim(),
      userEmail: userEmail.trim(),
      userRole: userRole.trim() || 'Workspace Owner',
    })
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
          <form onSubmit={handleProfileSave}>
            <div className="form-group">
              <label htmlFor="set-name">Display Name</label>
              <input
                id="set-name"
                className="form-input"
                type="text"
                value={userName}
                onChange={(e) => setUserName(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label htmlFor="set-email">Email Address</label>
              <input
                id="set-email"
                className="form-input"
                type="email"
                value={userEmail}
                onChange={(e) => setUserEmail(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label htmlFor="set-role">Title / Role</label>
              <input
                id="set-role"
                className="form-input"
                type="text"
                value={userRole}
                onChange={(e) => setUserRole(e.target.value)}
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

          <div className="toggle-row" style={{ marginTop: 12 }}>
            <div>
              <h4>Reset Interactive Demo Data</h4>
              <p>Restore default workspaces, projects, tasks, and activity feed.</p>
            </div>
            <button type="button" className="btn-secondary" onClick={handleReset}>
              <i className="fa-solid fa-rotate-left"></i> Reset
            </button>
          </div>
        </div>
      </section>
    </div>
  )
}
