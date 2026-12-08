import { useNavigate } from 'react-router-dom'

export function PasswordResetUnavailableView() {
  const navigate = useNavigate()

  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="auth-brand-logo">
            <i className="fa-solid fa-circle-nodes"></i>
            <span>Orbit Flow</span>
          </span>
          <button
            type="button"
            className="text-link-btn"
            onClick={() => navigate('/')}
          >
            &larr; Home
          </button>
        </div>

        <h2 className="auth-screen-title">Password reset unavailable</h2>
        <div className="auth-info-box" role="status">
          <i className="fa-solid fa-circle-info"></i>
          <span>
            Email-based password reset has been disabled because outbound email delivery is no
            longer active.
          </span>
        </div>
        <p className="auth-screen-desc">
          Sign in with Google using your Google account, or use your existing email and password.
        </p>

        <div className="auth-actions-stack">
          <button
            type="button"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center' }}
            onClick={() => navigate('/login', { replace: true })}
          >
            Back to Sign In
          </button>
        </div>
      </div>
    </div>
  )
}
