import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../components/AlertBanner.tsx'
import { AuthLayout } from '../components/AuthLayout.tsx'
import { FormField } from '../components/FormField.tsx'
import { ArrowLeftIcon } from '../components/Icons.tsx'
import { Link } from '../router/Link.tsx'
import { ROUTES } from '../router/router.ts'
import { validateEmail } from '../utils/validation.ts'

export function ForgotPasswordPage() {
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | undefined>()
  const [submittedNotice, setSubmittedNotice] = useState(false)

  useEffect(() => {
    document.title = 'Reset Password | MedCoord Hospital Portal'
  }, [])

  const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()

    const nextError = validateEmail(email)
    setError(nextError)

    if (nextError) {
      setSubmittedNotice(false)
      document.getElementById('reset-email')?.focus()
      return
    }

    setSubmittedNotice(true)
  }

  return (
    <AuthLayout
      eyebrow="Account Recovery"
      title="Reset your password"
      description="Enter the hospital email associated with your account to request a password reset link."
      footer={
        <Link to={ROUTES.login} className="back-link">
          <ArrowLeftIcon />
          <span>Return to sign in</span>
        </Link>
      }
    >
      <form className="auth-form" onSubmit={handleSubmit} noValidate>
        {submittedNotice ? (
          <AlertBanner
            variant="notice"
            title="Password reset request noted"
            message="Please contact your hospital administrator to complete password recovery for your account."
          />
        ) : null}

        <FormField
          id="reset-email"
          name="email"
          type="email"
          label="Hospital email"
          placeholder="name@hospital.org"
          autoComplete="email"
          value={email}
          error={error}
          onChange={(event) => {
            setEmail(event.target.value)
            setSubmittedNotice(false)
            if (error) {
              setError(validateEmail(event.target.value))
            }
          }}
          required
        />

        <button type="submit" className="btn-primary">
          Send Reset Link
        </button>
      </form>
    </AuthLayout>
  )
}
