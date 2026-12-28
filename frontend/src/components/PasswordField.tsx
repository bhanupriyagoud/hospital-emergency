import { useState } from 'react'
import type { InputHTMLAttributes, ReactNode } from 'react'
import { FormField } from './FormField.tsx'
import { EyeIcon, EyeOffIcon } from './Icons.tsx'

interface PasswordFieldProps
  extends Omit<InputHTMLAttributes<HTMLInputElement>, 'id' | 'type'> {
  id: string
  label: string
  error?: string
  hint?: string
  labelAction?: ReactNode
  startAdornment?: ReactNode
}

export function PasswordField({
  id,
  label,
  ...props
}: PasswordFieldProps) {
  const [visible, setVisible] = useState(false)

  const toggleButton = (
    <button
      type="button"
      className="password-toggle"
      onClick={() => setVisible((prev) => !prev)}
      aria-label={visible ? `Hide ${label.toLowerCase()}` : `Show ${label.toLowerCase()}`}
      aria-pressed={visible}
      aria-controls={id}
    >
      <span
        key={visible ? 'hide' : 'show'}
        className="password-toggle-icon"
        aria-hidden="true"
      >
        {visible ? <EyeOffIcon /> : <EyeIcon />}
      </span>
    </button>
  )

  return (
    <FormField
      id={id}
      label={label}
      type={visible ? 'text' : 'password'}
      endAdornment={toggleButton}
      {...props}
    />
  )
}
