import { useLocation, useNavigate } from 'react-router-dom'
import { useOrbit } from '../context/useOrbit'

const NAV_ITEMS = [
  { id: 'dashboard', path: '/dashboard', label: 'Dashboard', icon: 'fa-solid fa-house' },
  {
    id: 'workspaces',
    path: '/workspaces',
    label: 'Workspaces',
    icon: 'fa-solid fa-table-cells-large',
  },
  { id: 'projects', path: '/projects', label: 'Projects', icon: 'fa-regular fa-folder' },
  { id: 'tasks', path: '/tasks', label: 'Tasks', icon: 'fa-regular fa-square-check' },
  { id: 'analytics', path: '/analytics', label: 'Analytics', icon: 'fa-solid fa-chart-column' },
  { id: 'activity', path: '/activity', label: 'Activity', icon: 'fa-solid fa-clock-rotate-left' },
  { id: 'members', path: '/members', label: 'Members', icon: 'fa-solid fa-users' },
]

export default function Sidebar() {
  const { state, stats } = useOrbit()
  const navigate = useNavigate()
  const location = useLocation()
  const cleanPath = location.pathname.replace(/\/+$/, '') || '/'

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
        onClick={() => navigate('/dashboard')}
        title="Go to Orbit Flow Dashboard"
      >
        <i className="fa-solid fa-circle-nodes"></i>
        <span>Orbit Flow</span>
      </button>

      <nav className="sidebar-items" aria-label="Main navigation">
        <ul>
          {NAV_ITEMS.map((item) => {
            const badge = getBadge(item.id)
            const isActive = cleanPath === item.path
            return (
              <li key={item.id} className={`item-list ${isActive ? 'active' : ''}`}>
                <button
                  type="button"
                  className="nav-item-btn"
                  aria-label={item.label}
                  aria-current={isActive ? 'page' : undefined}
                  title={item.label}
                  onClick={() => navigate(item.path)}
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
          className={`settings-btn ${cleanPath === '/settings' ? 'active' : ''}`}
          aria-label="Settings"
          aria-current={cleanPath === '/settings' ? 'page' : undefined}
          title="Settings"
          onClick={() => navigate('/settings')}
        >
          <i className="fa-solid fa-gear"></i>
          <span>Settings</span>
        </button>
      </div>
    </aside>
  )
}
