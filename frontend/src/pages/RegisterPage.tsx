import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../components/AlertBanner.tsx'
import { AuthLayout } from '../components/AuthLayout.tsx'
import { FormField } from '../components/FormField.tsx'
import { PasswordField } from '../components/PasswordField.tsx'
import { RoleSelect } from '../components/RoleSelect.tsx'
import { Link } from '../router/Link.tsx'
import { ROUTES } from '../router/router.ts'
import { ApiError } from '../services/api.ts'
import { registerRequest } from '../services/authService.ts'
import type { HospitalRole } from '../types/api.ts'
import {
  validateConfirmPassword,
  validateEmail,
  validateFullName,
  validateNewPassword,
  validateRole,
} from '../utils/validation.ts'

interface RegisterPageProps {
  onRegistered: (email: string) => void
}

interface RegisterErrors {
  fullName?: string
  email?: string
  password?: string
  confirmPassword?: string
  role?: string
}

const FIELD_ORDER: Array<{ key: keyof RegisterErrors; id: string }> = [
  { key: 'fullName', id: 'register-full-name' },
  { key: 'email', id: 'register-email' },
  { key: 'role', id: 'register-role' },
  { key: 'password', id: 'register-password' },
  { key: 'confirmPassword', id: 'register-confirm-password' },
]

export function RegisterPage({ onRegistered }: RegisterPageProps) {
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [role, setRole] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [errors, setErrors] = useState<RegisterErrors>({})
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    document.title = 'Register | MedCoord Hospital Portal'
  }, [])

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (submitting) return

    const nextErrors: RegisterErrors = {
      fullName: validateFullName(fullName),
      email: validateEmail(email),
      role: validateRole(role),
      password: validateNewPassword(password),
      confirmPassword: validateConfirmPassword(password, confirmPassword),
    }

    setErrors(nextErrors)

    const firstInvalid = FIELD_ORDER.find(({ key }) => Boolean(nextErrors[key]))
    if (firstInvalid) {
      document.getElementById(firstInvalid.id)?.focus()
      return
    }

    setSubmitting(true)
    setSubmitError(null)
    try {
      const created = await registerRequest({
        full_name: fullName.trim(),
        email: email.trim().toLowerCase(),
        role: role as HospitalRole,
        password,
      })
      onRegistered(created.email)
    } catch (error) {
      setSubmitError(
        error instanceof ApiError
          ? error.message
          : 'Could not register account. Please try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <AuthLayout
      eyebrow="Staff Onboarding"
      title="Create a staff account"
      description="Register with your hospital email and staff role to access MedCoord. Patient registration is handled separately under Emergency Intake after signing in."
      footer={
        <>
          Already have an account? <Link to={ROUTES.login}>Sign In</Link>
        </>
      }
    >
      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        {submitError ? (
          <AlertBanner
            variant="error"
            title="Registration failed"
            message={submitError}
          />
        ) : null}

        <FormField
          id="register-full-name"
          name="fullName"
          type="text"
          label="Full name"
          placeholder="e.g. Dr. Ananya Patel"
          autoComplete="name"
          value={fullName}
          error={errors.fullName}
          disabled={submitting}
          onChange={(event) => {
            setFullName(event.target.value)
            if (errors.fullName) {
              setErrors((prev) => ({
                ...prev,
                fullName: validateFullName(event.target.value),
              }))
            }
          }}
          required
        />

        <FormField
          id="register-email"
          name="email"
          type="email"
          label="Hospital email"
          placeholder="name@hospital.org"
          autoComplete="email"
          value={email}
          error={errors.email}
          disabled={submitting}
          onChange={(event) => {
            setEmail(event.target.value)
            if (errors.email) {
              setErrors((prev) => ({
                ...prev,
                email: validateEmail(event.target.value),
              }))
            }
          }}
          required
        />

        <RoleSelect
          id="register-role"
          name="role"
          label="Hospital role"
          value={role}
          error={errors.role}
          disabled={submitting}
          onChange={(event) => {
            setRole(event.target.value)
            if (errors.role) {
              setErrors((prev) => ({
                ...prev,
                role: validateRole(event.target.value),
              }))
            }
          }}
          required
        />

        <PasswordField
          id="register-password"
          name="password"
          label="Password"
          placeholder="Create a strong password"
          autoComplete="new-password"
          hint="Use at least 8 characters with letters and numbers."
          value={password}
          error={errors.password}
          disabled={submitting}
          onChange={(event) => {
            const nextValue = event.target.value
            setPassword(nextValue)
            setErrors((prev) => ({
              ...prev,
              password: prev.password ? validateNewPassword(nextValue) : undefined,
              confirmPassword: prev.confirmPassword
                ? validateConfirmPassword(nextValue, confirmPassword)
                : undefined,
            }))
          }}
          required
        />

        <PasswordField
          id="register-confirm-password"
          name="confirmPassword"
          label="Confirm password"
          placeholder="Re-enter your password"
          autoComplete="new-password"
          value={confirmPassword}
          error={errors.confirmPassword}
          disabled={submitting}
          onChange={(event) => {
            setConfirmPassword(event.target.value)
            if (errors.confirmPassword) {
              setErrors((prev) => ({
                ...prev,
                confirmPassword: validateConfirmPassword(
                  password,
                  event.target.value,
                ),
              }))
            }
          }}
          required
        />

        <button type="submit" className="btn-primary" disabled={submitting}>
          {submitting ? 'Creating Account...' : 'Register Account'}
        </button>
      </form>
    </AuthLayout>
  )
}
