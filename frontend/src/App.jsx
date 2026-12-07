import {
  BrowserRouter,
  Navigate,
  Outlet,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from 'react-router-dom'
import AuthScreen from './components/AuthScreen'
import {
  AcceptWorkspaceInviteView,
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
import { getSafeRedirectPath } from './routes/routePaths'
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

function BackendUnavailableScreen() {
  const { connectionError, retrySessionInit } = useOrbit()
  const navigate = useNavigate()

  return (
    <div className="auth-page">
      <div className="auth-card" role="alert" aria-live="polite">
        <div className="auth-brand">
          <span className="auth-brand-logo">
            <i className="fa-solid fa-circle-nodes"></i>
            <span>Orbit Flow</span>
          </span>
          <button type="button" className="text-link-btn" onClick={() => navigate('/')}>
            &larr; Home
          </button>
        </div>

        <h2 className="auth-screen-title">Connecting to Server</h2>
        <div className="auth-alert">
          {connectionError ||
            'The server is temporarily unavailable or waking up. Your current page has been preserved.'}
        </div>
        <p className="auth-screen-desc">
          Please wait a moment and retry. Your session was not signed out.
        </p>

        <div className="auth-actions-stack">
          <button
            type="button"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={retrySessionInit}
          >
            Retry Connection
          </button>
        </div>
      </div>
    </div>
  )
}

function LandingRoute() {
  const { authStatus } = useOrbit()

  if (authStatus === 'checking') {
    return <LoadingDashboardSkeleton />
  }

  if (authStatus === 'authenticated') {
    return <Navigate to="/dashboard" replace />
  }

  return <LandingPage />
}

function GuestAuthRoute({ mode }) {
  const { authStatus } = useOrbit()
  const location = useLocation()

  if (authStatus === 'checking') {
    return <LoadingDashboardSkeleton />
  }

  if (authStatus === 'authenticated') {
    const destination = getSafeRedirectPath(location.state?.from, '/dashboard')
    return <Navigate to={destination} replace />
  }

  return <AuthScreen key={mode} initialMode={mode} />
}

function ProtectedRoute() {
  const { authStatus, isBootstrapping, apiError, clearApiError } = useOrbit()
  const location = useLocation()

  if (authStatus === 'checking' || (authStatus === 'authenticated' && isBootstrapping)) {
    return <LoadingDashboardSkeleton />
  }

  if (authStatus === 'unavailable') {
    return <BackendUnavailableScreen />
  }

  if (authStatus !== 'authenticated') {
    return <Navigate to="/login" replace state={{ from: location }} />
  }

  return (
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
        <Outlet />
      </main>
    </div>
  )
}

function FallbackRoute() {
  const { authStatus } = useOrbit()

  if (authStatus === 'checking') {
    return <LoadingDashboardSkeleton />
  }

  if (authStatus === 'unavailable') {
    return <BackendUnavailableScreen />
  }

  if (authStatus === 'authenticated') {
    return <Navigate to="/dashboard" replace />
  }

  return <Navigate to="/" replace />
}

function OrbitFlowRoutes() {
  return (
    <>
      <Routes>
        <Route path="/" element={<LandingRoute />} />
        <Route path="/login" element={<GuestAuthRoute mode="login" />} />
        <Route path="/register" element={<GuestAuthRoute mode="register" />} />
        <Route path="/verify-email" element={<VerifyEmailView />} />
        <Route path="/resend-verification" element={<ResendVerificationView />} />
        <Route path="/forgot-password" element={<ForgotPasswordView />} />
        <Route path="/reset-password" element={<ResetPasswordView />} />

        <Route element={<ProtectedRoute />}>
          <Route path="/accept-invite" element={<AcceptWorkspaceInviteView />} />
          <Route path="/dashboard" element={<DashboardView />} />
          <Route path="/workspaces" element={<WorkspacesView />} />
          <Route path="/projects" element={<ProjectsView />} />
          <Route path="/tasks" element={<TasksView />} />
          <Route path="/analytics" element={<AnalyticsView />} />
          <Route path="/activity" element={<ActivityView />} />
          <Route path="/members" element={<MembersView />} />
          <Route path="/settings" element={<SettingsView />} />
        </Route>

        <Route path="*" element={<FallbackRoute />} />
      </Routes>
      <ToastContainer />
    </>
  )
}

export default function App() {
  return (
    <BrowserRouter>
      <OrbitProvider>
        <OrbitFlowRoutes />
      </OrbitProvider>
    </BrowserRouter>
  )
}
