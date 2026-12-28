import { useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { ApiError } from '../../services/api.ts'
import { updateOwnProfile } from '../../services/authService.ts'
import type { UserPublic } from '../../types/api.ts'

interface AccountSettingsPanelProps {
  user: UserPublic
  onUserUpdated: (updated: UserPublic) => void
}

const DEFAULT_DEPARTMENTS = [
  'Emergency Dept (ED)',
  'Intensive Care (ICU)',
  'Cardiac Care (CCU)',
  'General Ward',
  'Trauma Unit',
  'Administration',
]

function formatLabel(value?: string): string {
  if (!value) return '—'
  return value.replace(/_/g, ' ').replace(/\b\w/g, (ch) => ch.toUpperCase())
}

export function AccountSettingsPanel({
  user,
  onUserUpdated,
}: AccountSettingsPanelProps) {
  const [fullName, setFullName] = useState(user.full_name)
  const [department, setDepartment] = useState(user.department ?? '')
  const [shiftDetails, setShiftDetails] = useState(user.shift_details ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault()
    if (saving) return
    if (fullName.trim().length < 2) {
      setError('Full name must contain at least 2 characters.')
      return
    }
    setSaving(true)
    setError(null)
    setNotice(null)
    try {
      const updated = await updateOwnProfile({
        full_name: fullName.trim(),
        department: department.trim(),
        shift_details: shiftDetails.trim(),
      })
      onUserUpdated(updated)
      setNotice('Your profile details have been saved.')
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Unable to save profile changes right now.',
      )
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="dash-module-view">
      <section className="dash-panel" aria-labelledby="profile-overview-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="profile-overview-title" className="dash-panel-title">
              My Profile &amp; Account Details
            </h2>
            <p className="dash-panel-sub">
              View your hospital staff credentials and update personal contact details
            </p>
          </div>
        </header>

        <dl className="detail-grid" style={{ marginBottom: '1.25rem' }}>
          <div>
            <dt>Staff ID</dt>
            <dd>{user.staff_code ?? '—'}</dd>
          </div>
          <div>
            <dt>Username</dt>
            <dd>@{user.username}</dd>
          </div>
          <div>
            <dt>Hospital Email</dt>
            <dd>{user.email}</dd>
          </div>
          <div>
            <dt>Assigned Role (Read-Only)</dt>
            <dd>{user.role_label}</dd>
          </div>
          <div>
            <dt>Approval Status</dt>
            <dd>{formatLabel(user.approval_status)}</dd>
          </div>
          <div>
            <dt>Availability / Account</dt>
            <dd>
              {formatLabel(user.availability_status)} &middot;{' '}
              {user.is_active ? 'Active' : 'Inactive'}
            </dd>
          </div>
        </dl>

        <form className="intake-form" onSubmit={handleSubmit} noValidate>
          {error ? (
            <AlertBanner variant="error" title="Could not save profile" message={error} />
          ) : null}
          {notice ? (
            <AlertBanner variant="notice" title="Profile updated" message={notice} />
          ) : null}

          <div className="intake-grid">
            <div className="form-field">
              <label htmlFor="profile-full-name" className="form-label">
                Full Name
              </label>
              <input
                id="profile-full-name"
                type="text"
                className="form-input"
                value={fullName}
                disabled={saving}
                onChange={(e) => setFullName(e.target.value)}
                required
              />
            </div>

            <div className="form-field">
              <label htmlFor="profile-department" className="form-label">
                Department
              </label>
              <input
                id="profile-department"
                type="text"
                className="form-input"
                list="profile-dept-list"
                placeholder="e.g. Emergency Dept (ED)"
                value={department}
                disabled={saving}
                onChange={(e) => setDepartment(e.target.value)}
              />
              <datalist id="profile-dept-list">
                {DEFAULT_DEPARTMENTS.map((d) => (
                  <option key={d} value={d} />
                ))}
              </datalist>
            </div>

            <div className="form-field intake-field--span2">
              <label htmlFor="profile-shift" className="form-label">
                Preferred Shift Details
              </label>
              <input
                id="profile-shift"
                type="text"
                className="form-input"
                placeholder="e.g. Day Shift (07:00 – 15:00)"
                value={shiftDetails}
                disabled={saving}
                onChange={(e) => setShiftDetails(e.target.value)}
              />
            </div>
          </div>

          <p className="form-hint">
            Role permissions, approval status, and account activation can only be
            changed by a Hospital Administrator.
          </p>

          <div className="intake-actions">
            <button
              type="submit"
              className="btn-primary intake-submit-btn"
              disabled={saving}
            >
              {saving ? 'Saving...' : 'Save Profile'}
            </button>
          </div>
        </form>
      </section>
    </div>
  )
}
