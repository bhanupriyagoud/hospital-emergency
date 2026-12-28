import type { InputHTMLAttributes, ReactNode } from 'react'

interface FormFieldProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id'> {
  id: string
  label: string
  error?: string
  hint?: string
  labelAction?: ReactNode
  startAdornment?: ReactNode
  endAdornment?: ReactNode
}

export function FormField({
  id,
  label,
  error,
  hint,
  labelAction,
  startAdornment,
  endAdornment,
  className = '',
  ...inputProps
}: FormFieldProps) {
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const describedBy =
    [error ? errorId : null, hint ? hintId : null]
      .filter(Boolean)
      .join(' ') || undefined

  const inputClasses = [
    'form-input',
    startAdornment ? 'form-input--with-start' : '',
    endAdornment ? 'form-input--with-toggle' : '',
    error ? 'form-input--error' : '',
    className,
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div className="form-field">
      <div className="form-label-row">
        <label htmlFor={id} className="form-label">
          {label}
        </label>
        {labelAction}
      </div>
      <div className="input-wrapper">
        {startAdornment ? (
          <span className="input-start-adornment" aria-hidden="true">
            {startAdornment}
          </span>
        ) : null}
        <input
          id={id}
          className={inputClasses}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          {...inputProps}
        />
        {endAdornment}
      </div>
      {hint && !error ? (
        <p id={hintId} className="form-hint">
          {hint}
        </p>
      ) : null}
      {error ? (
        <p id={errorId} className="form-error" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}
