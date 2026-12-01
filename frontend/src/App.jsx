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
  const { showLanding, activeTab } = useOrbit()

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

  return (
    <>
      {showLanding ? (
        <LandingPage />
      ) : (
        <div className="dashboard">
          <Sidebar />
          <main className="main-content">{renderActiveView()}</main>
        </div>
      )}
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
