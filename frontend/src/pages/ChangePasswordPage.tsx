import { useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../components/AlertBanner.tsx'
import { HospitalLogo } from '../components/HospitalLogo.tsx'
import { ApiError } from '../services/api.ts'
import { changePasswordRequest } from '../services/authService.ts'
import type { UserPublic } from '../types/api.ts'

interface ChangePasswordPageProps {
  user: UserPublic
  onChanged: (updated: UserPublic) => void
  onLogout: () => void
}

export function ChangePasswordPage({
  user,
  onChanged,
  onLogout,
}: ChangePasswordPageProps) {
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (saving) return
    if (newPassword.length < 10) {
      setError('New password must be at least 10 characters long.')
      return
    }
    if (!/[A-Za-z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setError('New password must include both letters and numbers.')
      return
    }
    if (newPassword !== confirmPassword) {
      setError('New password and confirmation do not match.')
      return
    }

    setSaving(true)
    setError(null)
    try {
      const updated = await changePasswordRequest({
        current_password: currentPassword,
        new_password: newPassword,
      })
      onChanged(updated)
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to update password. Please try again.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <div
      style={{
        minHeight: '100svh',
        display: 'grid',
        placeItems: 'center',
        background: 'linear-gradient(135deg, #f1f7fc 0%, #e1f1f5 100%)',
        padding: '1.5rem',
      }}
    >
      <div
        className="dash-panel"
        style={{ width: '100%', maxWidth: '460px', padding: '1.85rem' }}
      >
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', marginBottom: '1rem' }}>
          <HospitalLogo size="md" variant="light" />
          <div>
            <h1 className="dash-panel-title" style={{ margin: 0, fontSize: '1.25rem' }}>
              Change Initial Password
            </h1>
            <p className="dash-panel-sub" style={{ margin: '0.15rem 0 0' }}>
              Signed in as {user.full_name} ({user.role_label})
            </p>
          </div>
        </div>

        <AlertBanner
          variant="warning"
          title="Password update required"
          message="For security, you must replace your initial password before accessing the hospital command portal."
        />

        <form className="intake-form" onSubmit={handleSubmit} style={{ marginTop: '1rem' }}>
          {error ? (
            <AlertBanner variant="error" title="Could not change password" message={error} />
          ) : null}

          <div className="form-field">
            <label htmlFor="cp-current" className="form-label">
              Current Password
            </label>
            <input
              id="cp-current"
              type="password"
              className="form-input"
              value={currentPassword}
              disabled={saving}
              onChange={(e) => setCurrentPassword(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="cp-new" className="form-label">
              New Password (min 10 characters)
            </label>
            <input
              id="cp-new"
              type="password"
              className="form-input"
              value={newPassword}
              disabled={saving}
              onChange={(e) => setNewPassword(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="cp-confirm" className="form-label">
              Confirm New Password
            </label>
            <input
              id="cp-confirm"
              type="password"
              className="form-input"
              value={confirmPassword}
              disabled={saving}
              onChange={(e) => setConfirmPassword(e.target.value)}
              required
            />
          </div>

          <div className="intake-actions" style={{ justifyContent: 'space-between' }}>
            <button
              type="button"
              className="queue-refresh-btn"
              disabled={saving}
              onClick={onLogout}
            >
              Sign Out
            </button>
            <button
              type="submit"
              className="btn-primary intake-submit-btn"
              disabled={saving}
            >
              {saving ? 'Updating...' : 'Update Password'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
