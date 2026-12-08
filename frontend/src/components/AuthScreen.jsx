import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useOrbit } from '../context/useOrbit'
import { getSafeRedirectPath } from '../routes/routePaths'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const GOOGLE_CLIENT_ID = (import.meta.env.VITE_GOOGLE_CLIENT_ID || '').trim()

const PASSWORD_RULES = [
  {
    id: 'length',
    label: 'At least 8 characters',
    missingText: 'at least 8 characters',
    test: (v) => v.length >= 8,
  },
  {
    id: 'uppercase',
    label: 'One uppercase letter (A-Z)',
    missingText: 'one uppercase letter (A-Z)',
    test: (v) => /[A-Z]/.test(v),
  },
  {
    id: 'lowercase',
    label: 'One lowercase letter (a-z)',
    missingText: 'one lowercase letter (a-z)',
    test: (v) => /[a-z]/.test(v),
  },
  {
    id: 'number',
    label: 'One number (0-9)',
    missingText: 'one number (0-9)',
    test: (v) => /[0-9]/.test(v),
  },
  {
    id: 'special',
    label: 'One special character (e.g. @, #, $, !, %)',
    missingText: 'one special character (e.g. @, #, $, !, %)',
    test: (v) => /[^A-Za-z0-9\s]/.test(v),
  },
]

function getPasswordValidationError(value) {
  if (!value || !value.trim()) {
    return 'Password is required.'
  }
  const missing = PASSWORD_RULES.filter((rule) => !rule.test(value)).map(
    (rule) => rule.missingText,
  )
  if (missing.length === 0) {
    return ''
  }
  return `Password must include ${missing.join(', ')}.`
}

export default function AuthScreen({ initialMode = 'login' }) {
  const {
    setAuthPromptTab,
    loginUser,
    loginWithGoogle,
    registerUser,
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
  const [googleSubmitting, setGoogleSubmitting] = useState(false)
  const [googleScriptReady, setGoogleScriptReady] = useState(
    () => Boolean(typeof window !== 'undefined' && window.google?.accounts?.id),
  )
  const [serverError, setServerError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})

  const googleButtonRef = useRef(null)
  const googleCallbackRef = useRef(null)

  useEffect(() => {
    googleCallbackRef.current = async (response) => {
      const idToken = response?.credential
      if (!idToken) {
        setServerError('Google sign-in did not return an ID token. Please try again.')
        return
      }
      setGoogleSubmitting(true)
      setServerError('')
      clearSessionExpiredMessage()
      try {
        await loginWithGoogle(idToken)
        const redirectTo = getSafeRedirectPath(location.state?.from, '/dashboard')
        navigate(redirectTo, { replace: true })
      } catch (err) {
        setServerError(err?.message || 'Google sign-in failed. Please try again.')
      } finally {
        setGoogleSubmitting(false)
      }
    }
  }, [clearSessionExpiredMessage, location.state?.from, loginWithGoogle, navigate])

  useEffect(() => {
    if (!GOOGLE_CLIENT_ID) return undefined

    let timerId = null

    const initGoogleButton = () => {
      const gsi = window.google?.accounts?.id
      const container = googleButtonRef.current
      if (!gsi || !container) return false

      setGoogleScriptReady(true)
      gsi.initialize({
        client_id: GOOGLE_CLIENT_ID,
        callback: (res) => {
          googleCallbackRef.current?.(res)
        },
        ux_mode: 'popup',
      })
      container.innerHTML = ''
      const width = Math.min(340, Math.max(240, container.clientWidth || 340))
      gsi.renderButton(container, {
        type: 'standard',
        theme: 'outline',
        size: 'large',
        text: 'continue_with',
        shape: 'rectangular',
        logo_alignment: 'left',
        width,
      })
      return true
    }

    if (!initGoogleButton()) {
      const deadline = Date.now() + 5000
      timerId = window.setInterval(() => {
        if (initGoogleButton() || Date.now() >= deadline) {
          window.clearInterval(timerId)
        }
      }, 200)
    }

    return () => {
      if (timerId !== null) window.clearInterval(timerId)
    }
  }, [mode])

  const switchMode = (nextMode) => {
    setAuthPromptTab(nextMode)
    setServerError('')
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
    if (mode === 'register') {
      const passwordError = getPasswordValidationError(password)
      if (passwordError) {
        nextErrors.password = passwordError
      }
    } else if (!password) {
      nextErrors.password = 'Password is required.'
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
      const redirectTo = getSafeRedirectPath(location.state?.from, '/dashboard')
      navigate(redirectTo, { replace: true })
    } catch (err) {
      setServerError(err?.message || 'Authentication failed. Please try again.')
    } finally {
      setSubmitting(false)
    }
  }

  const handleFallbackGoogleClick = () => {
    if (!GOOGLE_CLIENT_ID) {
      setServerError('Google sign-in is not configured in this environment yet.')
      return
    }
    setServerError('Google Sign-In failed to load. Please check your connection and retry.')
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
              placeholder={
                mode === 'register'
                  ? 'Min. 8 chars, A-Z, a-z, 0-9 & symbol'
                  : 'Enter your password'
              }
              aria-describedby={mode === 'register' ? 'auth-password-requirements' : undefined}
              value={password}
              onChange={(e) => {
                const nextPassword = e.target.value
                setPassword(nextPassword)
                if (fieldErrors.password) {
                  setFieldErrors((prev) => ({
                    ...prev,
                    password:
                      mode === 'register' ? getPasswordValidationError(nextPassword) : '',
                  }))
                }
              }}
            />
            {fieldErrors.password && <p className="form-error">{fieldErrors.password}</p>}
            {mode === 'register' && (
              <div
                id="auth-password-requirements"
                className="auth-password-rules"
                aria-live="polite"
              >
                <p className="auth-password-rules-title">Password requirements:</p>
                <ul className="auth-password-rules-list">
                  {PASSWORD_RULES.map((rule) => {
                    const met = password.length > 0 && rule.test(password)
                    const showMissing = !met && (password.length > 0 || Boolean(fieldErrors.password))
                    const itemStateClass = met
                      ? 'is-met'
                      : showMissing
                        ? 'is-missing'
                        : 'is-pending'
                    const iconClass = met
                      ? 'fa-solid fa-circle-check'
                      : showMissing
                        ? 'fa-solid fa-circle-xmark'
                        : 'fa-regular fa-circle'
                    return (
                      <li key={rule.id} className={`auth-password-rule ${itemStateClass}`}>
                        <i className={iconClass} aria-hidden="true"></i>
                        <span>{rule.label}</span>
                      </li>
                    )
                  })}
                </ul>
              </div>
            )}
          </div>

          <button
            type="submit"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center', marginTop: 6 }}
            disabled={submitting || googleSubmitting}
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

        <div className="auth-divider" role="separator">
          <span>or</span>
        </div>

        <div className="auth-google-section">
          {GOOGLE_CLIENT_ID && (
            <div
              ref={googleButtonRef}
              className={`auth-google-slot ${googleSubmitting ? 'is-disabled' : ''}`}
              aria-label="Continue with Google"
            />
          )}
          {(!GOOGLE_CLIENT_ID || !googleScriptReady) && (
            <button
              type="button"
              className="btn-secondary auth-google-btn"
              disabled={submitting || googleSubmitting}
              onClick={handleFallbackGoogleClick}
            >
              <svg
                className="auth-google-icon"
                viewBox="0 0 24 24"
                width="18"
                height="18"
                aria-hidden="true"
              >
                <path
                  fill="#4285F4"
                  d="M23.745 12.27c0-.79-.07-1.54-.19-2.27H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-8.97Z"
                />
                <path
                  fill="#34A853"
                  d="M12 24c3.3 0 6.08-1.09 8.1-2.96l-3.88-3.05c-1.1.74-2.51 1.18-4.22 1.18-3.25 0-6.01-2.2-7-5.15H.99v3.14C3 21.14 7.18 24 12 24Z"
                />
                <path
                  fill="#FBBC05"
                  d="M5 14.02c-.25-.74-.39-1.53-.39-2.34s.14-1.6.39-2.34V6.2H.99A11.97 11.97 0 0 0 0 11.68c0 1.94.46 3.77 1.29 5.48L5 14.02Z"
                />
                <path
                  fill="#EA4335"
                  d="M12 4.77c1.8 0 3.41.62 4.68 1.84l3.51-3.51C18.08 1.19 15.3 0 12 0 7.18 0 3 2.86.99 6.2L5 9.34c.99-2.95 3.75-4.57 7-4.57Z"
                />
              </svg>
              <span>{googleSubmitting ? 'Signing in with Google...' : 'Continue with Google'}</span>
            </button>
          )}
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
