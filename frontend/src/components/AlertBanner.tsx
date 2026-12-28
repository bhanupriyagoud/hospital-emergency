import { AlertIcon, InfoIcon } from './Icons.tsx'

interface AlertBannerProps {
  variant?: 'notice' | 'warning' | 'error'
  title: string
  message: string
}

export function AlertBanner({
  variant = 'notice',
  title,
  message,
}: AlertBannerProps) {
  const role = variant === 'error' ? 'alert' : 'status'
  const modifier =
    variant === 'notice' ? '' : ` alert-banner--${variant}`
  const Icon = variant === 'notice' ? InfoIcon : AlertIcon

  return (
    <div className={`alert-banner${modifier}`} role={role} aria-live="polite">
      <Icon className="alert-icon" />
      <div>
        <strong className="alert-title">{title}</strong>
        <span>{message}</span>
      </div>
    </div>
  )
}
