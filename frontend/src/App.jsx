import AuthScreen from './components/AuthScreen'
import LandingPage from './components/LandingPage'
import Sidebar from './components/Sidebar'
import ToastContainer from './components/ToastContainer'
import { OrbitProvider } from './context/OrbitContext'
import { useOrbit } from './context/useOrbit'
import ActivityView from './views/ActivityView'
import AnalyticsView from './views/AnalyticsView'
import DashboardView from './views/DashboardView'
import MembersView from './views/MembersView'
import ProjectsView from './views/ProjectsView'
import SettingsView from './views/SettingsView'
import TasksView from './views/TasksView'
import WorkspacesView from './views/WorkspacesView'

function OrbitFlowShell() {
  const { showLanding, activeTab, apiMode, authStatus } = useOrbit()

  const renderActiveView = () => {
    switch (activeTab) {
      case 'dashboard':
        return <DashboardView />
      case 'workspaces':
        return <WorkspacesView />
      case 'projects':
        return <ProjectsView />
      case 'tasks':
        return <TasksView />
      case 'analytics':
        return <AnalyticsView />
      case 'activity':
        return <ActivityView />
      case 'members':
        return <MembersView />
      case 'settings':
        return <SettingsView />
      default:
        return <DashboardView />
    }
  }

  let body
  if (showLanding) {
    body = <LandingPage />
  } else if (apiMode === 'api' && authStatus === 'checking') {
    body = (
      <div className="auth-page">
        <div className="auth-card" style={{ textAlign: 'center' }}>
          <span className="auth-brand-logo" style={{ justifyContent: 'center' }}>
            <i className="fa-solid fa-circle-nodes"></i>
            <span>Orbit Flow</span>
          </span>
          <p style={{ marginTop: 12, color: '#6b746d', fontSize: '0.9rem' }}>
            Checking your session...
          </p>
        </div>
      </div>
    )
  } else if (apiMode === 'api' && authStatus !== 'authenticated') {
    body = <AuthScreen />
  } else {
    body = (
      <div className="dashboard">
        <Sidebar />
        <main className="main-content">{renderActiveView()}</main>
      </div>
    )
  }

  return (
    <>
      {body}
      <ToastContainer />
    </>
  )
}

export default function App() {
  return (
    <OrbitProvider>
      <OrbitFlowShell />
    </OrbitProvider>
  )
}
