import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import type { LoginBannerNotice } from '../App.tsx'
import { AlertBanner } from '../components/AlertBanner.tsx'
import { FormField } from '../components/FormField.tsx'
import { HospitalLogo } from '../components/HospitalLogo.tsx'
import {
  ArrowRightIcon,
  CheckIcon,
  LockIcon,
  ShieldCheckIcon,
  UserIcon,
  UserPlusIcon,
} from '../components/Icons.tsx'
import { LoginBackgroundDecor } from '../components/LoginBackgroundDecor.tsx'
import { LoginBrandPanel } from '../components/LoginBrandPanel.tsx'
import { PasswordField } from '../components/PasswordField.tsx'
import { Link } from '../router/Link.tsx'
import { ROUTES } from '../router/router.ts'
import { ApiError } from '../services/api.ts'
import { loginRequest } from '../services/authService.ts'
import type { AuthSessionResponse } from '../types/api.ts'
import {
  validateIdentifier,
  validateLoginPassword,
} from '../utils/validation.ts'
import '../styles/login.css'

interface LoginPageProps {
  onAuthenticated: (session: AuthSessionResponse) => void
  initialNotice?: LoginBannerNotice | null
}

interface LoginErrors {
  identifier?: string
  password?: string
}

export function LoginPage({ onAuthenticated, initialNotice }: LoginPageProps) {
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [rememberMe, setRememberMe] = useState(false)
  const [errors, setErrors] = useState<LoginErrors>({})
  const [submitting, setSubmitting] = useState(false)
  const [notice, setNotice] = useState<LoginBannerNotice | null>(null)
  const displayedNotice = notice ?? initialNotice ?? null

  useEffect(() => {
    document.title = 'Login | Hospital Emergency Resource Coordination'
    document.documentElement.classList.add('login-page-active')
    document.body.classList.add('login-page-active')
    return () => {
      document.documentElement.classList.remove('login-page-active')
      document.body.classList.remove('login-page-active')
    }
  }, [])

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    const nextErrors: LoginErrors = {
      identifier: validateIdentifier(identifier),
      password: validateLoginPassword(password),
    }

    setErrors(nextErrors)

    if (nextErrors.identifier || nextErrors.password) {
      const firstInvalidId = nextErrors.identifier
        ? 'login-identifier'
        : 'login-password'
      document.getElementById(firstInvalidId)?.focus()
      return
    }

    setSubmitting(true)
    setNotice(null)
    try {
      const session = await loginRequest({
        identifier: identifier.trim(),
        password,
        remember_me: rememberMe,
      })
      onAuthenticated(session)
    } catch (error) {
      const message =
        error instanceof ApiError
          ? error.message
          : 'Unable to complete login right now. Please try again.'
      setNotice({
        variant: 'error',
        title: 'Sign in failed',
        message,
      })
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="login-page">
      <div className="login-page-content">
        <LoginBrandPanel />

        <main className="login-form-panel">
        <LoginBackgroundDecor />

        <div className="login-top-badges">
          <div
            className="secure-indicator"
            aria-label="Connection is secure and encrypted"
          >
            <span className="secure-indicator-dot" aria-hidden="true" />
            <ShieldCheckIcon size={15} className="secure-indicator-icon" />
            <span>Secure &amp; Encrypted</span>
          </div>
        </div>

        <section className="login-card" aria-labelledby="login-heading">
          <header className="login-card-header">
            <HospitalLogo
              size="md"
              variant="light"
              className="login-card-logo"
            />
            <h2 id="login-heading" className="login-card-title">
              Welcome Back!
            </h2>
            <p className="login-card-subtitle">
              Sign in to your hospital account.
            </p>
          </header>

          <form className="login-form" onSubmit={handleSubmit} noValidate>
            {displayedNotice ? (
              <AlertBanner
                variant={displayedNotice.variant}
                title={displayedNotice.title}
                message={displayedNotice.message}
              />
            ) : null}

            <FormField
              id="login-identifier"
              name="identifier"
              type="text"
              label="Username or Email"
              placeholder="Enter your username or email"
              autoComplete="username"
              startAdornment={<UserIcon size={18} />}
              value={identifier}
              error={errors.identifier}
              disabled={submitting}
              onChange={(event) => {
                const value = event.target.value
                setIdentifier(value)
                if (errors.identifier) {
                  setErrors((prev) => ({
                    ...prev,
                    identifier: validateIdentifier(value),
                  }))
                }
              }}
              required
            />

            <PasswordField
              id="login-password"
              name="password"
              label="Password"
              placeholder="Enter your password"
              autoComplete="current-password"
              startAdornment={<LockIcon size={18} />}
              value={password}
              error={errors.password}
              disabled={submitting}
              onChange={(event) => {
                const value = event.target.value
                setPassword(value)
                if (errors.password) {
                  setErrors((prev) => ({
                    ...prev,
                    password: validateLoginPassword(value),
                  }))
                }
              }}
              required
            />

            <div className="login-options-row">
              <label className="login-checkbox-label" htmlFor="login-remember">
                <input
                  id="login-remember"
                  name="rememberMe"
                  type="checkbox"
                  className="login-checkbox-input"
                  checked={rememberMe}
                  disabled={submitting}
                  onChange={(event) => setRememberMe(event.target.checked)}
                />
                <span className="login-checkbox-box" aria-hidden="true">
                  <CheckIcon size={12} />
                </span>
                <span>Remember Me</span>
              </label>

              <Link to={ROUTES.forgotPassword} className="login-forgot-link">
                Forgot Password?
              </Link>
            </div>

            <button
              type="submit"
              className="login-submit-btn"
              disabled={submitting}
            >
              <span>{submitting ? 'Signing in...' : 'Login'}</span>
              {submitting ? null : (
                <ArrowRightIcon size={18} className="login-submit-arrow" />
              )}
            </button>
          </form>

          <div className="login-divider" role="separator">
            <span>OR</span>
          </div>

          <p className="login-new-user-prompt">New to MedCoord?</p>

          <Link to={ROUTES.register} className="login-register-btn">
            <UserPlusIcon size={18} />
            <span>Register New Account</span>
          </Link>

          <p className="login-security-note">
            <ShieldCheckIcon size={15} />
            <span>Your data is safe with us.</span>
          </p>

          <p className="login-staff-note">
            Hospital staff portal only. Patient registration is managed under
            Emergency Intake; patient login is a separate workflow.
          </p>
        </section>
        </main>
      </div>
    </div>
  )
}
