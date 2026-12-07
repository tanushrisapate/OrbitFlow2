import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { useOrbit } from '../context/useOrbit'

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

function AuthFrame({ onBackHome, children }) {
  return (
    <div className="auth-page">
      <div className="auth-card">
        <div className="auth-brand">
          <span className="auth-brand-logo">
            <i className="fa-solid fa-circle-nodes"></i>
            <span>Orbit Flow</span>
          </span>
          <button type="button" className="text-link-btn" onClick={onBackHome}>
            &larr; Home
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function VerifyEmailView() {
  const { authViewEmail, verifyEmailToken } = useOrbit()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()

  const [initialToken] = useState(
    () => searchParams.get('token') || location.state?.token || '',
  )
  const [initialEmail] = useState(
    () => searchParams.get('email') || location.state?.email || authViewEmail || '',
  )

  const [manualToken, setManualToken] = useState(initialToken)
  const [status, setStatus] = useState(initialToken ? 'verifying' : 'idle')
  const [message, setMessage] = useState('')
  const [errorDetail, setErrorDetail] = useState('')
  const autoSubmittedRef = useRef('')

  useEffect(() => {
    if (searchParams.has('token') || searchParams.has('email')) {
      setSearchParams({}, { replace: true })
    }
  }, [searchParams, setSearchParams])

  useEffect(() => {
    const token = initialToken.trim()
    if (!token || autoSubmittedRef.current === token) return
    autoSubmittedRef.current = token
    verifyEmailToken(token)
      .then((res) => {
        setStatus('success')
        setMessage(res?.detail || 'Email verified successfully. You can now sign in.')
        setErrorDetail('')
      })
      .catch((err) => {
        const msg = err?.message || 'Verification failed. Please request a new link.'
        setStatus(msg.toLowerCase().includes('expired') ? 'expired' : 'error')
        setErrorDetail(msg)
      })
  }, [initialToken, verifyEmailToken])

  const handleManualVerify = async (e) => {
    e.preventDefault()
    const clean = manualToken.trim()
    if (!clean) {
      setErrorDetail('Please enter the verification token from your email.')
      setStatus('error')
      return
    }
    setStatus('verifying')
    setErrorDetail('')
    try {
      const res = await verifyEmailToken(clean)
      setStatus('success')
      setMessage(res?.detail || 'Email verified successfully. You can now sign in.')
    } catch (err) {
      const msg = err?.message || 'Verification failed. Please request a new link.'
      setStatus(msg.toLowerCase().includes('expired') ? 'expired' : 'error')
      setErrorDetail(msg)
    }
  }

  return (
    <AuthFrame onBackHome={() => navigate('/')}>
      <h2 className="auth-screen-title">Verify Email Address</h2>

      {status === 'verifying' && (
        <div className="auth-info-box" role="status">
          <i className="fa-solid fa-spinner fa-spin"></i>
          <span>Verifying your email address...</span>
        </div>
      )}

      {status === 'success' && (
        <>
          <div className="auth-success" role="status">
            <i className="fa-solid fa-circle-check"></i>
            <span>{message}</span>
          </div>
          <button
            type="button"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center', marginTop: 8 }}
            onClick={() => navigate('/login', { state: { email: initialEmail } })}
          >
            Continue to Sign In
          </button>
        </>
      )}

      {(status === 'expired' || status === 'error') && (
        <>
          <div className="auth-alert" role="alert">
            {errorDetail}
          </div>
          <div className="auth-actions-stack">
            <button
              type="button"
              className="btn-primary"
              style={{ width: '100%', justifyContent: 'center' }}
              onClick={() =>
                navigate('/resend-verification', { state: { email: initialEmail } })
              }
            >
              Resend Verification Email
            </button>
            <button
              type="button"
              className="btn-secondary"
              style={{ width: '100%', justifyContent: 'center' }}
              onClick={() => navigate('/login')}
            >
              Back to Sign In
            </button>
          </div>
        </>
      )}

      {status === 'idle' && (
        <form onSubmit={handleManualVerify} noValidate>
          <p className="auth-screen-desc">
            Paste the verification token from your email or click the verification link sent to your
            inbox.
          </p>
          <div className="form-group">
            <label htmlFor="verify-token-input">Verification Token</label>
            <input
              id="verify-token-input"
              className="form-input"
              type="text"
              placeholder="Paste verification token"
              value={manualToken}
              onChange={(e) => setManualToken(e.target.value)}
            />
          </div>
          <button
            type="submit"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center' }}
          >
            Verify Email
          </button>
          <div className="auth-links-row">
            <button
              type="button"
              className="auth-link-inline"
              onClick={() =>
                navigate('/resend-verification', { state: { email: initialEmail } })
              }
            >
              Resend verification email
            </button>
            <button
              type="button"
              className="auth-link-inline"
              onClick={() => navigate('/login')}
            >
              Back to Sign In
            </button>
          </div>
        </form>
      )}
    </AuthFrame>
  )
}

export function ResendVerificationView() {
  const { authViewEmail, resendVerificationEmail } = useOrbit()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()
  const [email, setEmail] = useState(
    () => searchParams.get('email') || location.state?.email || authViewEmail || '',
  )
  const [fieldError, setFieldError] = useState('')
  const [serverError, setServerError] = useState('')
  const [successMsg, setSuccessMsg] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    const cleanEmail = email.trim()
    if (!cleanEmail || !EMAIL_RE.test(cleanEmail)) {
      setFieldError('Please enter a valid email address.')
      return
    }
    setSubmitting(true)
    setFieldError('')
    setServerError('')
    try {
      const res = await resendVerificationEmail(cleanEmail)
      setSuccessMsg(
        res?.detail ||
          'If an unverified account exists for that email, a verification link has been sent.',
      )
    } catch (err) {
      setServerError(err?.message || 'Unable to send verification email right now.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthFrame onBackHome={() => navigate('/')}>
      <h2 className="auth-screen-title">Resend Verification Email</h2>
      <p className="auth-screen-desc">
        Enter your email address and we will send a fresh verification link if your account is not
        yet verified.
      </p>

      {serverError && (
        <div className="auth-alert" role="alert">
          {serverError}
        </div>
      )}
      {successMsg && (
        <div className="auth-success" role="status">
          <i className="fa-solid fa-envelope-circle-check"></i>
          <span>{successMsg}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <div className="form-group">
          <label htmlFor="resend-email">Email Address</label>
          <input
            id="resend-email"
            className={`form-input ${fieldError ? 'input-error' : ''}`}
            type="email"
            placeholder="you@orbitflow.com"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value)
              if (fieldError) setFieldError('')
            }}
          />
          {fieldError && <p className="form-error">{fieldError}</p>}
        </div>

        <button
          type="submit"
          className="btn-primary"
          style={{ width: '100%', justifyContent: 'center' }}
          disabled={submitting}
        >
          {submitting ? 'Sending...' : 'Send Verification Link'}
        </button>
      </form>

      <div className="auth-links-row">
        <button
          type="button"
          className="auth-link-inline"
          onClick={() => navigate('/verify-email', { state: { email } })}
        >
          Have a verification token?
        </button>
        <button
          type="button"
          className="auth-link-inline"
          onClick={() => navigate('/login', { state: { email } })}
        >
          Back to Sign In
        </button>
      </div>
    </AuthFrame>
  )
}

export function ForgotPasswordView() {
  const { authViewEmail, requestPasswordReset } = useOrbit()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams] = useSearchParams()
  const [email, setEmail] = useState(
    () => searchParams.get('email') || location.state?.email || authViewEmail || '',
  )
  const [fieldError, setFieldError] = useState('')
  const [serverError, setServerError] = useState('')
  const [successMsg, setSuccessMsg] = useState('')
  const [submitting, setSubmitting] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    const cleanEmail = email.trim()
    if (!cleanEmail || !EMAIL_RE.test(cleanEmail)) {
      setFieldError('Please enter a valid email address.')
      return
    }
    setSubmitting(true)
    setFieldError('')
    setServerError('')
    try {
      const res = await requestPasswordReset(cleanEmail)
      setSuccessMsg(
        res?.detail || 'If an account exists for that email, a password reset link has been sent.',
      )
    } catch (err) {
      setServerError(err?.message || 'Unable to process password reset request.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthFrame onBackHome={() => navigate('/')}>
      <h2 className="auth-screen-title">Forgot Password</h2>
      <p className="auth-screen-desc">
        Enter the email address associated with your account and we will send instructions to reset
        your password.
      </p>

      {serverError && (
        <div className="auth-alert" role="alert">
          {serverError}
        </div>
      )}
      {successMsg && (
        <div className="auth-success" role="status">
          <i className="fa-solid fa-envelope-circle-check"></i>
          <span>{successMsg}</span>
        </div>
      )}

      <form onSubmit={handleSubmit} noValidate>
        <div className="form-group">
          <label htmlFor="forgot-email">Email Address</label>
          <input
            id="forgot-email"
            className={`form-input ${fieldError ? 'input-error' : ''}`}
            type="email"
            placeholder="you@orbitflow.com"
            value={email}
            onChange={(e) => {
              setEmail(e.target.value)
              if (fieldError) setFieldError('')
            }}
          />
          {fieldError && <p className="form-error">{fieldError}</p>}
        </div>

        <button
          type="submit"
          className="btn-primary"
          style={{ width: '100%', justifyContent: 'center' }}
          disabled={submitting}
        >
          {submitting ? 'Sending Reset Link...' : 'Send Reset Link'}
        </button>
      </form>

      <div className="auth-links-row">
        <button
          type="button"
          className="auth-link-inline"
          onClick={() => navigate('/login', { state: { email } })}
        >
          &larr; Back to Sign In
        </button>
      </div>
    </AuthFrame>
  )
}

export function ResetPasswordView() {
  const { confirmPasswordReset } = useOrbit()
  const navigate = useNavigate()
  const location = useLocation()
  const [searchParams, setSearchParams] = useSearchParams()
  const [initialToken] = useState(
    () => searchParams.get('token') || location.state?.token || '',
  )
  const [token, setToken] = useState(initialToken)
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [serverError, setServerError] = useState('')
  const [successMsg, setSuccessMsg] = useState('')
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (searchParams.has('token') || searchParams.has('email')) {
      setSearchParams({}, { replace: true })
    }
  }, [searchParams, setSearchParams])

  const handleSubmit = async (e) => {
    e.preventDefault()
    const cleanToken = token.trim()
    const errors = {}
    if (!cleanToken) {
      errors.token = 'Reset token is required.'
    }
    if (!newPassword || newPassword.length < 8) {
      errors.newPassword = 'New password must be at least 8 characters.'
    }
    if (confirmPassword !== newPassword) {
      errors.confirmPassword = 'Passwords do not match.'
    }
    if (Object.keys(errors).length > 0) {
      setFieldErrors(errors)
      return
    }

    setSubmitting(true)
    setFieldErrors({})
    setServerError('')
    try {
      const res = await confirmPasswordReset({ token: cleanToken, newPassword })
      setSuccessMsg(
        res?.detail || 'Password has been reset successfully. You can now sign in.',
      )
      setNewPassword('')
      setConfirmPassword('')
    } catch (err) {
      setServerError(err?.message || 'Reset link is invalid or has expired.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthFrame onBackHome={() => navigate('/')}>
      <h2 className="auth-screen-title">Reset Password</h2>
      <p className="auth-screen-desc">Choose a strong new password for your Orbit Flow account.</p>

      {serverError && (
        <div className="auth-alert" role="alert">
          {serverError}
        </div>
      )}

      {successMsg ? (
        <>
          <div className="auth-success" role="status">
            <i className="fa-solid fa-circle-check"></i>
            <span>{successMsg}</span>
          </div>
          <button
            type="button"
            className="btn-primary"
            style={{ width: '100%', justifyContent: 'center', marginTop: 8 }}
            onClick={() => navigate('/login')}
          >
            Sign In with New Password
          </button>
        </>
      ) : (
        <>
          <form onSubmit={handleSubmit} noValidate>
            {!initialToken && (
              <div className="form-group">
                <label htmlFor="reset-token">Reset Token</label>
                <input
                  id="reset-token"
                  className={`form-input ${fieldErrors.token ? 'input-error' : ''}`}
                  type="text"
                  placeholder="Paste reset token"
                  value={token}
                  onChange={(e) => {
                    setToken(e.target.value)
                    if (fieldErrors.token) setFieldErrors((p) => ({ ...p, token: '' }))
                  }}
                />
                {fieldErrors.token && <p className="form-error">{fieldErrors.token}</p>}
              </div>
            )}

            <div className="form-group">
              <label htmlFor="reset-new-password">New Password</label>
              <input
                id="reset-new-password"
                className={`form-input ${fieldErrors.newPassword ? 'input-error' : ''}`}
                type="password"
                placeholder="Minimum 8 characters"
                value={newPassword}
                onChange={(e) => {
                  setNewPassword(e.target.value)
                  if (fieldErrors.newPassword) setFieldErrors((p) => ({ ...p, newPassword: '' }))
                }}
              />
              {fieldErrors.newPassword && (
                <p className="form-error">{fieldErrors.newPassword}</p>
              )}
            </div>

            <div className="form-group">
              <label htmlFor="reset-confirm-password">Confirm New Password</label>
              <input
                id="reset-confirm-password"
                className={`form-input ${fieldErrors.confirmPassword ? 'input-error' : ''}`}
                type="password"
                placeholder="Re-enter your new password"
                value={confirmPassword}
                onChange={(e) => {
                  setConfirmPassword(e.target.value)
                  if (fieldErrors.confirmPassword) {
                    setFieldErrors((p) => ({ ...p, confirmPassword: '' }))
                  }
                }}
              />
              {fieldErrors.confirmPassword && (
                <p className="form-error">{fieldErrors.confirmPassword}</p>
              )}
            </div>

            <button
              type="submit"
              className="btn-primary"
              style={{ width: '100%', justifyContent: 'center' }}
              disabled={submitting}
            >
              {submitting ? 'Resetting Password...' : 'Reset Password'}
            </button>
          </form>

          <div className="auth-links-row">
            <button
              type="button"
              className="auth-link-inline"
              onClick={() => navigate('/forgot-password')}
            >
              Request a new reset link
            </button>
            <button
              type="button"
              className="auth-link-inline"
              onClick={() => navigate('/login')}
            >
              Back to Sign In
            </button>
          </div>
        </>
      )}
    </AuthFrame>
  )
}

export function AcceptWorkspaceInviteView() {
  const { acceptWorkspaceInvitation } = useOrbit()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [initialToken] = useState(() => searchParams.get('token') || '')
  const [status, setStatus] = useState(initialToken ? 'accepting' : 'error')
  const [errorDetail, setErrorDetail] = useState(
    initialToken ? '' : 'Missing workspace invitation token.',
  )
  const submittedRef = useRef('')

  useEffect(() => {
    if (searchParams.has('token')) {
      setSearchParams({}, { replace: true })
    }
  }, [searchParams, setSearchParams])

  useEffect(() => {
    const clean = initialToken.trim()
    if (!clean || submittedRef.current === clean) return
    submittedRef.current = clean
    acceptWorkspaceInvitation(clean)
      .then(() => {
        setStatus('success')
      })
      .catch((err) => {
        setStatus('error')
        setErrorDetail(err?.message || 'Unable to accept workspace invitation.')
      })
  }, [acceptWorkspaceInvitation, initialToken])

  return (
    <AuthFrame onBackHome={() => navigate('/dashboard')}>
      <h2 className="auth-screen-title">Workspace Invitation</h2>
      {status === 'accepting' && (
        <p className="auth-screen-desc">Accepting your workspace invitation...</p>
      )}
      {status === 'success' && (
        <>
          <div className="auth-success">You have joined the workspace!</div>
          <div className="auth-actions-stack">
            <button
              type="button"
              className="btn-primary"
              style={{ width: '100%', justifyContent: 'center' }}
              onClick={() => navigate('/workspaces', { replace: true })}
            >
              Open Workspaces
            </button>
          </div>
        </>
      )}
      {status === 'error' && (
        <>
          <div className="auth-alert">{errorDetail}</div>
          <div className="auth-actions-stack">
            <button
              type="button"
              className="btn-secondary"
              style={{ width: '100%', justifyContent: 'center' }}
              onClick={() => navigate('/workspaces', { replace: true })}
            >
              Back to Workspaces
            </button>
          </div>
        </>
      )}
    </AuthFrame>
  )
}
