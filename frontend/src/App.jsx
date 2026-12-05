import AuthScreen from './components/AuthScreen'
import {
  ForgotPasswordView,
  ResendVerificationView,
  ResetPasswordView,
  VerifyEmailView,
} from './components/AuthRecoveryScreens'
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

function LoadingDashboardSkeleton() {
  return (
    <div className="dashboard" aria-busy="true" aria-label="Loading workspace data">
      <aside className="sidebar">
        <div className="skeleton-line lg" style={{ width: '68%', marginBottom: 24 }} />
        <div className="skeleton-line" style={{ width: '90%', marginBottom: 14 }} />
        <div className="skeleton-line" style={{ width: '82%', marginBottom: 14 }} />
        <div className="skeleton-line" style={{ width: '86%', marginBottom: 14 }} />
        <div className="skeleton-line" style={{ width: '74%', marginBottom: 14 }} />
      </aside>
      <main className="main-content">
        <div className="skeleton-header">
          <div>
            <div className="skeleton-line lg" style={{ width: 180, marginBottom: 8 }} />
            <div className="skeleton-line sm" style={{ width: 280 }} />
          </div>
          <div className="skeleton-pill" />
        </div>
        <div className="skeleton-stats-grid">
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
          <div className="skeleton-card" />
        </div>
        <div className="skeleton-panel" />
      </main>
    </div>
  )
}

function OrbitFlowShell() {
  const {
    showLanding,
    activeTab,
    apiMode,
    authStatus,
    authView,
    isBootstrapping,
    apiError,
    clearApiError,
  } = useOrbit()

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
  if (authView === 'verify-email') {
    body = <VerifyEmailView />
  } else if (authView === 'resend-verification') {
    body = <ResendVerificationView />
  } else if (authView === 'forgot-password') {
    body = <ForgotPasswordView />
  } else if (authView === 'reset-password') {
    body = <ResetPasswordView />
  } else if (showLanding) {
    body = <LandingPage />
  } else if (apiMode === 'api' && (authStatus === 'checking' || isBootstrapping)) {
    body = <LoadingDashboardSkeleton />
  } else if (apiMode === 'api' && authStatus !== 'authenticated') {
    body = <AuthScreen />
  } else {
    body = (
      <div className="dashboard">
        <Sidebar />
        <main className="main-content">
          {apiError && (
            <div className="api-error-banner" role="alert">
              <div className="api-error-banner-text">
                <i className="fa-solid fa-wifi"></i>
                <span>{apiError}</span>
              </div>
              <button
                type="button"
                className="api-error-dismiss"
                aria-label="Dismiss error"
                onClick={clearApiError}
              >
                <i className="fa-solid fa-xmark"></i>
              </button>
            </div>
          )}
          {renderActiveView()}
        </main>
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
