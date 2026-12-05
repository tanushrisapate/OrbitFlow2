import { useState } from 'react'
import { useOrbit } from '../context/useOrbit'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export default function AuthScreen() {
  const {
    authPromptTab,
    setAuthPromptTab,
    setShowLanding,
    loginUser,
    registerUser,
    sessionExpiredMessage,
    clearSessionExpiredMessage,
  } = useOrbit()

  const [mode, setMode] = useState(authPromptTab || 'login')
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [serverError, setServerError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const switchMode = (nextMode) => {
    setMode(nextMode)
    setAuthPromptTab(nextMode)
    setServerError('')
    setFieldErrors({})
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
    clearSessionExpiredMessage()
    try {
      if (mode === 'register') {
        await registerUser({
          fullName: cleanName,
          email: cleanEmail,
          password,
        })
      } else {
        await loginUser({
          email: cleanEmail,
          password,
        })
      }
    } catch (err) {
      setServerError(err?.message || 'Authentication failed. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  const displayError = serverError || sessionExpiredMessage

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
            onClick={() => setShowLanding(true)}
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
