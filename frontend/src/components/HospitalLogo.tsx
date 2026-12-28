interface HospitalLogoProps {
  size?: 'md' | 'lg'
  variant?: 'dark' | 'light'
  className?: string
}

export function HospitalLogo({
  size = 'lg',
  variant = 'dark',
  className = '',
}: HospitalLogoProps) {
  const dimension = size === 'lg' ? 68 : 56
  const gradId = `med-logo-grad-${size}-${variant}`
  const glowId = `med-logo-glow-${size}-${variant}`

  return (
    <div
      className={`hospital-logo hospital-logo--${size} hospital-logo--${variant} ${className}`.trim()}
      aria-hidden="true"
    >
      <svg
        width={dimension}
        height={dimension}
        viewBox="0 0 64 64"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient
            id={gradId}
            x1="6"
            y1="4"
            x2="58"
            y2="60"
            gradientUnits="userSpaceOnUse"
          >
            {variant === 'dark' ? (
              <>
                <stop offset="0%" stopColor="#36D6D0" />
                <stop offset="52%" stopColor="#009C9A" />
                <stop offset="100%" stopColor="#005B6A" />
              </>
            ) : (
              <>
                <stop offset="0%" stopColor="#009C9A" />
                <stop offset="100%" stopColor="#004B5A" />
              </>
            )}
          </linearGradient>
          <radialGradient id={glowId} cx="50%" cy="22%" r="65%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.28" />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
          </radialGradient>
        </defs>

        <rect
          x="3"
          y="3"
          width="58"
          height="58"
          rx="16"
          fill={`url(#${gradId})`}
        />
        <rect
          x="3"
          y="3"
          width="58"
          height="58"
          rx="16"
          fill={`url(#${glowId})`}
        />
        <rect
          x="3.75"
          y="3.75"
          width="56.5"
          height="56.5"
          rx="15.25"
          stroke={variant === 'dark' ? '#8CF2EE' : '#36D6D0'}
          strokeOpacity="0.45"
          strokeWidth="1.5"
        />

        {/* Crisp medical cross */}
        <path
          d="M27 16.5C27 15.1193 28.1193 14 29.5 14H34.5C35.8807 14 37 15.1193 37 16.5V27H47.5C48.8807 27 50 28.1193 50 29.5V34.5C50 35.8807 48.8807 37 47.5 37H37V47.5C37 48.8807 35.8807 50 34.5 50H29.5C28.1193 50 27 48.8807 27 47.5V37H16.5C15.1193 37 14 35.8807 14 34.5V29.5C14 28.1193 15.1193 27 16.5 27H27V16.5Z"
          fill="#FFFFFF"
        />

        {/* Emergency ECG pulse accent cutting across cross */}
        <path
          d="M17.5 32.5H24.2L26.9 27.6L31.4 37.8L35.4 25.5L38.3 32.5H46.5"
          stroke={variant === 'dark' ? '#006875' : '#073B4C'}
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    </div>
  )
}
