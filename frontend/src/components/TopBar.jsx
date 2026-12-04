import { useEffect, useRef, useState } from 'react'
import { useOrbit } from '../context/useOrbit'

export default function TopBar({ title, subtitle, rightSlot = null }) {
  const {
    state,
    apiMode,
    authUser,
    currentUserMember,
    setActiveTab,
    setShowLanding,
    logoutUser,
    setSelectedProjectFilter,
    markAllNotificationsRead,
    markNotificationRead,
  } = useOrbit()

  const [openMenu, setOpenMenu] = useState(null)
  const actionsRef = useRef(null)

  const unreadCount = state.notifications.filter((n) => !n.read).length

  useEffect(() => {
    const handleOutside = (e) => {
      if (actionsRef.current && !actionsRef.current.contains(e.target)) {
        setOpenMenu(null)
      }
    }
    document.addEventListener('mousedown', handleOutside)
    return () => document.removeEventListener('mousedown', handleOutside)
  }, [])

  const handleNotificationClick = (noti) => {
    markNotificationRead(noti.id)
    if (noti.projectId) {
      const projectExists =
        noti.projectId === 'all' || state.projects.some((p) => p.id === noti.projectId)
      setSelectedProjectFilter(projectExists ? noti.projectId : 'all')
    }
    if (noti.targetTab) {
      setActiveTab(noti.targetTab)
    }
    setOpenMenu(null)
  }

  return (
    <header className="page-top-bar">
      <div className="page-heading">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>

      <div className="top-actions" ref={actionsRef}>
        {rightSlot}

        <button
          type="button"
          className="top-noti"
          aria-label="Notifications"
          onClick={() => setOpenMenu((prev) => (prev === 'noti' ? null : 'noti'))}
        >
          <i className="fa-regular fa-bell"></i>
          {unreadCount > 0 && <span className="notification-dot" />}
        </button>

        <button
          type="button"
          className="profile-pic"
          aria-label="User profile menu"
          onClick={() => setOpenMenu((prev) => (prev === 'profile' ? null : 'profile'))}
        >
          {currentUserMember.initials}
        </button>

        {openMenu === 'noti' && (
          <div className="popover-menu" role="menu">
            <div className="popover-header">
              <h4>Notifications ({unreadCount})</h4>
              {unreadCount > 0 && (
                <button type="button" className="text-link-btn" onClick={markAllNotificationsRead}>
                  Mark all read
                </button>
              )}
            </div>
            {state.notifications.length === 0 ? (
              <div className="popover-item">No notifications yet.</div>
            ) : (
              state.notifications.map((noti) => (
                <button
                  key={noti.id}
                  type="button"
                  className={`popover-item ${noti.read ? '' : 'unread'}`}
                  onClick={() => handleNotificationClick(noti)}
                >
                  <i
                    className={
                      noti.read ? 'fa-regular fa-circle' : 'fa-solid fa-circle-dot'
                    }
                    style={{ color: '#28783a', marginTop: 3 }}
                  ></i>
                  <div>
                    <span>{noti.title}</span>
                    <span className="popover-meta">{noti.time}</span>
                  </div>
                </button>
              ))
            )}
          </div>
        )}

        {openMenu === 'profile' && (
          <div className="popover-menu compact" role="menu">
            <div className="popover-header">
              <div>
                <h4>{currentUserMember.name}</h4>
                <span className="popover-meta">
                  {authUser?.email || currentUserMember.email || state.settings.userRole}
                </span>
              </div>
            </div>
            <button
              type="button"
              className="popover-item"
              onClick={() => {
                setActiveTab('settings')
                setOpenMenu(null)
              }}
            >
              <i className="fa-solid fa-gear"></i>
              <span>Settings & Profile</span>
            </button>
            <button
              type="button"
              className="popover-item"
              onClick={() => {
                setShowLanding(true)
                setOpenMenu(null)
              }}
            >
              <i className="fa-solid fa-arrow-up-right-from-square"></i>
              <span>View Landing Page</span>
            </button>
            {apiMode === 'api' && (
              <button
                type="button"
                className="popover-item danger"
                onClick={() => {
                  setOpenMenu(null)
                  logoutUser()
                }}
              >
                <i className="fa-solid fa-right-from-bracket"></i>
                <span>Sign Out</span>
              </button>
            )}
          </div>
        )}
      </div>
    </header>
  )
}
