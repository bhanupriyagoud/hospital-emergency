export const HOSPITAL_ROLES = [
  { value: 'emergency_coordinator', label: 'Emergency Coordinator' },
  { value: 'physician', label: 'Physician / Attending' },
  { value: 'triage_nurse', label: 'Triage Nurse' },
  { value: 'ambulance_dispatcher', label: 'Ambulance Dispatcher' },
  { value: 'supply_manager', label: 'Supply Manager' },
  { value: 'administrator', label: 'Hospital Administrator' },
] as const

export const SELF_REGISTERABLE_ROLES = HOSPITAL_ROLES.filter(
  (role) => role.value !== 'administrator',
)

export type HospitalRole = (typeof HOSPITAL_ROLES)[number]['value']

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

export function validateFullName(value: string): string | undefined {
  const trimmed = value.trim()
  if (!trimmed) return 'Full name is required.'
  if (trimmed.length < 2) return 'Enter at least 2 characters.'
  return undefined
}

export function validateEmail(value: string): string | undefined {
  const trimmed = value.trim()
  if (!trimmed) return 'Email address is required.'
  if (!EMAIL_PATTERN.test(trimmed)) return 'Enter a valid email address.'
  return undefined
}

export function validateIdentifier(value: string): string | undefined {
  const trimmed = value.trim()
  if (!trimmed) return 'Username or email is required.'
  if (trimmed.length < 3) return 'Enter at least 3 characters.'
  if (trimmed.includes('@') && !EMAIL_PATTERN.test(trimmed)) {
    return 'Enter a valid email address.'
  }
  return undefined
}

export function validateLoginPassword(value: string): string | undefined {
  if (!value) return 'Password is required.'
  return undefined
}

export function validateNewPassword(value: string): string | undefined {
  if (!value) return 'Password is required.'
  if (value.length < 8) return 'Use at least 8 characters.'
  if (!/[A-Za-z]/.test(value) || !/\d/.test(value)) {
    return 'Include at least one letter and one number.'
  }
  return undefined
}

export function validateConfirmPassword(
  password: string,
  confirmPassword: string,
): string | undefined {
  if (!confirmPassword) return 'Please confirm your password.'
  if (password !== confirmPassword) return 'Passwords do not match.'
  return undefined
}

export function validateRole(value: string): string | undefined {
  if (!value) return 'Select your hospital role.'
  const isAllowed = SELF_REGISTERABLE_ROLES.some((role) => role.value === value)
  if (!isAllowed) {
    return 'Select a permitted staff role. Administrator accounts require approval.'
  }
  return undefined
}
