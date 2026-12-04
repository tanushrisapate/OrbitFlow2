import { useOrbit } from '../context/useOrbit'

const NAV_ITEMS = [
  { id: 'dashboard', label: 'Dashboard', icon: 'fa-solid fa-house' },
  { id: 'workspaces', label: 'Workspaces', icon: 'fa-solid fa-table-cells-large' },
  { id: 'projects', label: 'Projects', icon: 'fa-regular fa-folder' },
  { id: 'tasks', label: 'Tasks', icon: 'fa-regular fa-square-check' },
  { id: 'analytics', label: 'Analytics', icon: 'fa-solid fa-chart-column' },
  { id: 'activity', label: 'Activity', icon: 'fa-solid fa-clock-rotate-left' },
  { id: 'members', label: 'Members', icon: 'fa-solid fa-users' },
]

export default function Sidebar() {
  const { activeTab, setActiveTab, setShowLanding, state, stats } = useOrbit()

  const getBadge = (id) => {
    if (id === 'workspaces') return state.workspaces.length
    if (id === 'projects') return state.projects.length
    if (id === 'tasks') return stats.pending
    return null
  }

  return (
    <aside className="sidebar">
      <button
        type="button"
        className="logo"
        onClick={() => setShowLanding(true)}
        title="Back to Orbit Flow Home"
      >
        <i className="fa-solid fa-circle-nodes"></i>
        <span>Orbit Flow</span>
      </button>

      <nav className="sidebar-items" aria-label="Main navigation">
        <ul>
          {NAV_ITEMS.map((item) => {
            const badge = getBadge(item.id)
            return (
              <li
                key={item.id}
                className={`item-list ${activeTab === item.id ? 'active' : ''}`}
              >
                <button
                  type="button"
                  className="nav-item-btn"
                  aria-label={item.label}
                  title={item.label}
                  onClick={() => setActiveTab(item.id)}
                >
                  <i className={item.icon}></i>
                  <span>{item.label}</span>
                  {badge !== null && <em className="nav-badge">{badge}</em>}
                </button>
              </li>
            )
          })}
        </ul>
      </nav>

      <div className="sidebar-bottom">
        <button
          type="button"
          className={`settings-btn ${activeTab === 'settings' ? 'active' : ''}`}
          aria-label="Settings"
          title="Settings"
          onClick={() => setActiveTab('settings')}
        >
          <i className="fa-solid fa-gear"></i>
          <span>Settings</span>
        </button>
      </div>
    </aside>
  )
}
