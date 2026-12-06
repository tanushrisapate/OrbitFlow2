import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useOrbit } from '../context/useOrbit'
import { getSafeRedirectPath } from '../routes/routePaths'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default function AuthScreen({ initialMode = 'login' }) {
  const {
    setAuthPromptTab,
    loginUser,
    registerUser,
    resendVerificationEmail,
    authViewEmail,
    sessionExpiredMessage,
    clearSessionExpiredMessage,
  } = useOrbit()
  const navigate = useNavigate()
  const location = useLocation()

  const mode = initialMode
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState(() => location.state?.email || authViewEmail || '')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [resending, setResending] = useState(false)
  const [serverError, setServerError] = useState('')
  const [unverifiedNotice, setUnverifiedNotice] = useState(false)
  const [pendingVerificationEmail, setPendingVerificationEmail] = useState('')
  const [pendingMessage, setPendingMessage] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const switchMode = (nextMode) => {
    setAuthPromptTab(nextMode)
    setServerError('')
    setUnverifiedNotice(false)
    setPendingVerificationEmail('')
    setPendingMessage('')
    setFieldErrors({})
    navigate(nextMode === 'register' ? '/register' : '/login', {
      state: location.state,
    })
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    const cleanEmail = email.trim()
    const cleanName = fullName.trim()
    const nextErrors = {}

    if (mode === 'register' && cleanName.length < 2) {
      nextErrors.fullName = 'Full name must be at least 2 characters.'
    }
    if (!cleanEmail || !EMAIL_RE.test(cleanEmail)) {
      nextErrors.email = 'Please enter a valid email address.'
    }
    if (!password || (mode === 'register' && password.length < 8)) {
      nextErrors.password =
        mode === 'register'
          ? 'Password must be at least 8 characters.'
          : 'Password is required.'
    }

    if (Object.keys(nextErrors).length > 0) {
      setFieldErrors(nextErrors)
      return
    }

    setSubmitting(true)
    setServerError('')
    setUnverifiedNotice(false)
    clearSessionExpiredMessage()
    try {
      if (mode === 'register') {
        const reg = await registerUser({
          fullName: cleanName,
          email: cleanEmail,
          password,
        })
        if (reg?.verificationRequired === false && reg?.accessToken) {
          const redirectTo = getSafeRedirectPath(location.state?.from, '/dashboard')
          navigate(redirectTo, { replace: true })
        } else {
          setPendingVerificationEmail(reg?.email || cleanEmail)
          setPendingMessage(
            reg?.detail ||
              'Account created! Please check your email and click the verification link before signing in.',
          )
          setPassword('')
        }
      } else {
        await loginUser({
          email: cleanEmail,
          password,
        })
        const redirectTo = getSafeRedirectPath(location.state?.from, '/dashboard')
        navigate(redirectTo, { replace: true })
      }
    } catch (err) {
      const msg = err?.message || 'Authentication failed. Please try again.'
      setServerError(msg)
      if (err?.status === 403 && msg.toLowerCase().includes('verify')) {
        setUnverifiedNotice(true)
      }
    } finally {
      setSubmitting(false)
    }
  }

  const handleQuickResend = async () => {
    const targetEmail = (pendingVerificationEmail || email).trim()
    if (!targetEmail || resending) return
    setResending(true)
    setServerError('')
    try {
      const res = await resendVerificationEmail(targetEmail)
      setPendingMessage(
        res?.detail ||
          'If an unverified account exists for that email, a verification link has been sent.',
      )
    } catch (err) {
      setServerError(err?.message || 'Unable to resend verification email.')
    } finally {
      setResending(false)
    }
  }

  const displayError = serverError || sessionExpiredMessage

  if (pendingVerificationEmail) {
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

          <h2 className="auth-screen-title">Check your email</h2>
          <div className="auth-success" role="status">
            <i className="fa-solid fa-envelope-circle-check"></i>
            <span>{pendingMessage}</span>
          </div>
          <p className="auth-screen-desc">
            Verification link sent to <strong>{pendingVerificationEmail}</strong>. Once verified,
            you can sign in to access your workspaces.
          </p>

          {serverError && (
            <div className="auth-alert" role="alert">
              {serverError}
            </div>
          )}

          <div className="auth-actions-stack">
            <button
              type="button"
              className="btn-primary"
              style={{ width: '100%', justifyContent: 'center' }}
              disabled={resending}
              onClick={handleQuickResend}
            >
              {resending ? 'Resending...' : 'Resend Verification Email'}
            </button>
            <button
              type="button"
              className="btn-secondary"
              style={{ width: '100%', justifyContent: 'center' }}
              onClick={() =>
                navigate('/verify-email', { state: { email: pendingVerificationEmail } })
              }
            >
              Verify with Token
            </button>
            <button
              type="button"
              className="text-link-btn"
              style={{ alignSelf: 'center', marginTop: 4 }}
              onClick={() => {
                setPendingVerificationEmail('')
                switchMode('login')
              }}
            >
              Back to Sign In
            </button>
          </div>
        </div>
      </div>
    )
  }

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

        <div className="auth-tabs" role="tablist" aria-label="Authentication mode">
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'login'}
            className={`auth-tab-btn ${mode === 'login' ? 'active' : ''}`}
            onClick={() => switchMode('login')}
          >
            Sign In
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={mode === 'register'}
            className={`auth-tab-btn ${mode === 'register' ? 'active' : ''}`}
            onClick={() => switchMode('register')}
          >
            Create Account
          </button>
        </div>

        {displayError && (
          <div className="auth-alert" role="alert">
            {displayError}
          </div>
        )}

        <form onSubmit={handleSubmit} noValidate>
          {mode === 'register' && (
            <div className="form-group">
              <label htmlFor="auth-fullname">Full Name</label>
              <input
                id="auth-fullname"
                className={`form-input ${fieldErrors.fullName ? 'input-error' : ''}`}
                type="text"
                placeholder="e.g., Tanushri Sapate"
                value={fullName}
                onChange={(e) => {
                  setFullName(e.target.value)
                  if (fieldErrors.fullName) {
                    setFieldErrors((prev) => ({ ...prev, fullName: '' }))
                  }
                }}
              />
              {fieldErrors.fullName && <p className="form-error">{fieldErrors.fullName}</p>}
            </div>
          )}

          <div className="form-group">
            <label htmlFor="auth-email">Email Address</label>
            <input
              id="auth-email"
              className={`form-input ${fieldErrors.email ? 'input-error' : ''}`}
              type="email"
              placeholder="you@orbitflow.com"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value)
                if (fieldErrors.email) setFieldErrors((prev) => ({ ...prev, email: '' }))
              }}
            />
            {fieldErrors.email && <p className="form-error">{fieldErrors.email}</p>}
          </div>

          <div className="form-group">
            <label htmlFor="auth-password">Password</label>
            <input
              id="auth-password"
              className={`form-input ${fieldErrors.password ? 'input-error' : ''}`}
              type="password"
              placeholder={mode === 'register' ? 'Minimum 8 characters' : 'Enter your password'}
              value={password}
              onChange={(e) => {
                setPassword(e.target.value)
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({ ...prev, password: '' }))
                }
              }}
            />
            {fieldErrors.password && <p className="form-error">{fieldErrors.password}</p>}
          </div>

          <button
            type="submit"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center', marginTop: 6 }}
            disabled={submitting}
          >
            {submitting
              ? mode === 'register'
                ? 'Creating account...'
                : 'Signing in...'
              : mode === 'register'
                ? 'Create Account'
                : 'Sign In'}
          </button>
        </form>

        <div className="auth-links-row">
          {mode === 'login' && (
            <button
              type="button"
              className="auth-link-inline"
              onClick={() => navigate('/forgot-password', { state: { email } })}
            >
              Forgot password?
            </button>
          )}
          <button
            type="button"
            className={`auth-link-inline ${unverifiedNotice ? 'active-link' : ''}`}
            onClick={() => navigate('/resend-verification', { state: { email } })}
          >
            Resend verification email
          </button>
        </div>

        {import.meta.env.DEV && (
          <div className="auth-hint">
            <strong>Demo accounts:</strong> Seeded team emails (such as{' '}
            <code>tanushri@orbitflow.com</code>, <code>neha@orbitflow.com</code>, or{' '}
            <code>aarav@orbitflow.com</code>) can set a password once via{' '}
            <strong>Create Account</strong>, or register any new email to start an isolated
            workspace.
          </div>
        )}
      </div>
    </div>
  )
}
