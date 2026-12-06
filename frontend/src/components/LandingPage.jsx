import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { useOrbit } from '../context/useOrbit'

export default function LandingPage() {
  const {
    state,
    stats,
    apiMode,
    authStatus,
    authUser,
    logoutUser,
    moveTask,
  } = useOrbit()
  const navigate = useNavigate()
  const [previewTab, setPreviewTab] = useState('tasks')
  const [activeNav, setActiveNav] = useState('home')

  const isSignedIn = apiMode === 'offline' || authStatus === 'authenticated'
  const sampleTasks = isSignedIn ? state.tasks.slice(0, 4) : []
  const sampleWorkspaces = isSignedIn ? state.workspaces.slice(0, 3) : []

  const scrollToSection = (id, navId) => {
    setActiveNav(navId)
    const el = document.getElementById(id)
    if (el) el.scrollIntoView({ behavior: 'smooth' })
  }

  return (
    <div className="landing-page" id="landing-top">
      <header className="landing-header">
        <nav className="landing-navbar">
          <button
            type="button"
            className="landing-logo"
            onClick={() => scrollToSection('landing-top', 'home')}
          >
            <i className="fa-solid fa-circle-nodes"></i>
            <span>Orbit Flow</span>
          </button>

          <ul className="landing-nav-menu">
            <li>
              <button
                type="button"
                className={`landing-nav-link ${activeNav === 'home' ? 'active' : ''}`}
                onClick={() => scrollToSection('landing-top', 'home')}
              >
                Home
              </button>
            </li>
            <li>
              <button
                type="button"
                className={`landing-nav-link ${activeNav === 'features' ? 'active' : ''}`}
                onClick={() => scrollToSection('landing-features', 'features')}
              >
                Features
              </button>
            </li>
            <li>
              <button
                type="button"
                className={`landing-nav-link ${activeNav === 'about' ? 'active' : ''}`}
                onClick={() => scrollToSection('landing-about', 'about')}
              >
                About
              </button>
            </li>
          </ul>

          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            {apiMode === 'api' && authStatus === 'authenticated' && (
              <button
                type="button"
                className="btn-secondary"
                onClick={logoutUser}
              >
                Sign Out
              </button>
            )}
            <button
              type="button"
              className="landing-nav-cta"
              onClick={() => navigate(authStatus === 'authenticated' ? '/dashboard' : '/login')}
            >
              {authStatus === 'authenticated' && authUser
                ? `Open App (${authUser.fullName.split(' ')[0]})`
                : apiMode === 'api'
                  ? 'Sign In'
                  : 'Get Started'}{' '}
              <i className="fa-solid fa-arrow-right"></i>
            </button>
          </div>
        </nav>
      </header>

      <main>
        <section className="landing-hero">
          <div>
            <span className="hero-badge">
              <i className="fa-solid fa-sparkles"></i> Interactive Workspace Ready
            </span>
            <h1 className="hero-title">
              Plan. Track. Collaborate.
              <br />
              All in <span className="highlight">Orbit Flow.</span>
            </h1>
            <p className="hero-desc">
              A simple and powerful workspace to manage projects, tasks, and team progress in one
              place. Try toggling tasks right here or jump straight into the interactive workspace.
            </p>

            <div className="hero-buttons">
              <button
                type="button"
                className="btn-hero-primary"
                onClick={() => navigate('/dashboard')}
              >
                Open Workspace <i className="fa-solid fa-arrow-right"></i>
              </button>
              <button
                type="button"
                className="btn-hero-secondary"
                onClick={() => navigate('/tasks')}
              >
                Try Kanban Board
              </button>
            </div>

            <div className="hero-live-stats">
              <div className="hero-live-stat">
                <strong>{state.workspaces.length}</strong>
                <span>Workspaces</span>
              </div>
              <div className="hero-live-stat">
                <strong>{state.projects.length}</strong>
                <span>Active Projects</span>
              </div>
              <div className="hero-live-stat">
                <strong>{stats.completed}/{stats.total}</strong>
                <span>Tasks Completed</span>
              </div>
            </div>
          </div>

          <div className="hero-preview-card" aria-label="Interactive live workspace preview">
            <div className="preview-card-header">
              <div className="preview-dots">
                <span></span>
                <span></span>
                <span></span>
              </div>
              <span style={{ fontSize: '0.76rem', color: '#5f6b62', fontWeight: 600 }}>
                Live Preview • {stats.completionRate}% Done
              </span>
            </div>

            <div className="preview-tabs">
              <button
                type="button"
                className={`preview-tab ${previewTab === 'tasks' ? 'active' : ''}`}
                onClick={() => setPreviewTab('tasks')}
              >
                Quick Tasks
              </button>
              <button
                type="button"
                className={`preview-tab ${previewTab === 'workspaces' ? 'active' : ''}`}
                onClick={() => setPreviewTab('workspaces')}
              >
                Workspaces
              </button>
              <button
                type="button"
                className={`preview-tab ${previewTab === 'progress' ? 'active' : ''}`}
                onClick={() => setPreviewTab('progress')}
              >
                Progress
              </button>
            </div>

            <div className="preview-body">
              {previewTab === 'tasks' && (
                <div>
                  {sampleTasks.length === 0 ? (
                    <p style={{ fontSize: '0.84rem', color: '#6b746d', padding: '18px 0' }}>
                      No tasks yet. Open the workspace to create your first task.
                    </p>
                  ) : (
                    sampleTasks.map((task) => {
                      const isDone = task.status === 'done'
                      return (
                        <div key={task.id} className="preview-list-item">
                          <button
                            type="button"
                            className={`preview-check-btn ${isDone ? 'done' : ''}`}
                            onClick={() => moveTask(task.id, isDone ? 'todo' : 'done')}
                            title="Click to toggle completion"
                          >
                            <span className="preview-check-box">
                              {isDone && <i className="fa-solid fa-check"></i>}
                            </span>
                            <span>{task.title}</span>
                          </button>
                          <span className={`priority ${task.priority}`}>{task.priority}</span>
                        </div>
                      )
                    })
                  )}
                </div>
              )}

              {previewTab === 'workspaces' && (
                <div>
                  {sampleWorkspaces.length === 0 ? (
                    <p style={{ fontSize: '0.84rem', color: '#6b746d', padding: '18px 0' }}>
                      No workspaces yet. Open the app to create a workspace.
                    </p>
                  ) : (
                    sampleWorkspaces.map((ws) => {
                      const projectCount = state.projects.filter((p) => p.workspaceId === ws.id).length
                      return (
                        <div key={ws.id} className="preview-list-item">
                          <div>
                            <strong style={{ fontSize: '0.86rem' }}>{ws.name}</strong>
                            <div style={{ fontSize: '0.74rem', color: '#6b746d' }}>
                              {projectCount} projects • {ws.memberIds.length} members
                            </div>
                          </div>
                          <button
                            type="button"
                            className="text-link-btn"
                            onClick={() => navigate('/workspaces')}
                          >
                            Open &rarr;
                          </button>
                        </div>
                      )
                    })
                  )}
                </div>
              )}

              {previewTab === 'progress' && (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 14, paddingTop: 6 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.85rem' }}>
                    <span>Overall Completion</span>
                    <strong>{stats.completionRate}%</strong>
                  </div>
                  <div className="progress-track">
                    <div className="progress-fill" style={{ width: `${stats.completionRate}%` }}></div>
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.78rem', color: '#6b746d' }}>
                    <span>Completed: {stats.completed}</span>
                    <span>In Progress: {stats.inProgress}</span>
                    <span>To Do: {stats.todo}</span>
                  </div>
                  <button
                    type="button"
                    className="btn-primary"
                    style={{ marginTop: 8 }}
                    onClick={() => navigate('/analytics')}
                  >
                    Explore Full Analytics
                  </button>
                </div>
              )}
            </div>
          </div>
        </section>

        <section className="landing-features" id="landing-features">
          <div className="feature-grid">
            <button
              type="button"
              className="feature-card"
              onClick={() => navigate('/workspaces')}
            >
              <div className="feature-icon-box">
                <i className="fa-solid fa-table-cells-large"></i>
              </div>
              <div>
                <h3>Workspaces</h3>
                <p>Organise your teams</p>
              </div>
            </button>

            <button
              type="button"
              className="feature-card"
              onClick={() => navigate('/projects')}
            >
              <div className="feature-icon-box">
                <i className="fa-regular fa-folder"></i>
              </div>
              <div>
                <h3>Projects</h3>
                <p>Plan and track work</p>
              </div>
            </button>

            <button
              type="button"
              className="feature-card"
              onClick={() => navigate('/tasks')}
            >
              <div className="feature-icon-box">
                <i className="fa-regular fa-square-check"></i>
              </div>
              <div>
                <h3>Tasks</h3>
                <p>Assign, prioritize, and deliver</p>
              </div>
            </button>

            <button
              type="button"
              className="feature-card"
              onClick={() => navigate('/analytics')}
            >
              <div className="feature-icon-box">
                <i className="fa-solid fa-chart-column"></i>
              </div>
              <div>
                <h3>Analytics</h3>
                <p>Measure progress live</p>
              </div>
            </button>
          </div>
        </section>
      </main>

      <section className="landing-about" id="landing-about">
        <div className="landing-about-inner">
          <div>
            <h2>Built for focused team collaboration</h2>
            <p>
              Orbit Flow connects workspaces, projects, Kanban boards, task discussions, and
              productivity analytics in a single responsive React frontend — persisted automatically
              in your browser.
            </p>
          </div>
          <button
            type="button"
            className="btn-primary"
            onClick={() => navigate('/dashboard')}
          >
            Launch Dashboard <i className="fa-solid fa-arrow-right"></i>
          </button>
        </div>
      </section>
    </div>
  )
}
