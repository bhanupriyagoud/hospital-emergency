import type { SelectHTMLAttributes } from 'react'
import { SELF_REGISTERABLE_ROLES } from '../utils/validation.ts'

interface RoleSelectProps
  extends Omit<SelectHTMLAttributes<HTMLSelectElement>, 'id'> {
  id: string
  label: string
  error?: string
}

export function RoleSelect({ id, label, error, ...props }: RoleSelectProps) {
  const errorId = `${id}-error`
  const hintId = `${id}-hint`

  return (
    <div className="form-field">
      <label htmlFor={id} className="form-label">
        {label}
      </label>
      <select
        id={id}
        className={`form-select${error ? ' form-select--error' : ''}`}
        aria-invalid={Boolean(error)}
        aria-describedby={error ? errorId : hintId}
        {...props}
      >
        <option value="">Select a role</option>
        {SELF_REGISTERABLE_ROLES.map((role) => (
          <option key={role.value} value={role.value}>
            {role.label}
          </option>
        ))}
      </select>
      {error ? (
        <p id={errorId} className="form-error" role="alert">
          {error}
        </p>
      ) : (
        <p id={hintId} className="form-hint">
          Administrator accounts require authorized approval and cannot be self-registered.
        </p>
      )}
    </div>
  )
}
