interface DoctorAvatarProps {
  size?: 'sm' | 'md' | 'lg'
  showStatusDot?: boolean
  animated?: boolean
  className?: string
}

/**
 * Clean, modern illustrated doctor portrait wearing a white medical coat
 * and stethoscope. Scales sharply at any size with zero network dependency.
 */
export function DoctorAvatar({
  size = 'md',
  showStatusDot = false,
  animated = false,
  className = '',
}: DoctorAvatarProps) {
  const px = size === 'lg' ? 56 : size === 'md' ? 44 : 30

  return (
    <span
      className={`doc-avatar doc-avatar--${size}${animated ? ' doc-avatar--animated' : ''} ${className}`.trim()}
      style={{ width: px, height: px }}
      aria-hidden="true"
    >
      <svg
        width={px}
        height={px}
        viewBox="0 0 96 96"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
      >
        <defs>
          <linearGradient id={`doc-bg-${size}`} x1="0" y1="0" x2="96" y2="96" gradientUnits="userSpaceOnUse">
            <stop offset="0%" stopColor="#E0F7F6" />
            <stop offset="55%" stopColor="#F1F7FC" />
            <stop offset="100%" stopColor="#BFECE9" />
          </linearGradient>
          <clipPath id={`doc-clip-${size}`}>
            <circle cx="48" cy="48" r="46" />
          </clipPath>
        </defs>

        <circle cx="48" cy="48" r="46" fill={`url(#doc-bg-${size})`} />

        <g clipPath={`url(#doc-clip-${size})`}>
          {/* White coat shoulders */}
          <path
            d="M12 96C14 75 28 66 48 66C68 66 82 75 84 96H12Z"
            fill="#FFFFFF"
            stroke="#CBE0EB"
            strokeWidth="1.5"
          />
          {/* Teal scrub V-neck inside coat */}
          <path d="M36 67L48 90L60 67H36Z" fill="#009C9A" />
          {/* Coat lapels */}
          <path d="M36 67L28 79L41 96H48L36 67Z" fill="#F4F9FC" stroke="#CBE0EB" strokeWidth="1" />
          <path d="M60 67L68 79L55 96H48L60 67Z" fill="#F4F9FC" stroke="#CBE0EB" strokeWidth="1" />

          {/* Subtle coat pocket */}
          <rect x="61" y="82" width="12" height="2" rx="1" fill="#CBE0EB" />
          <rect x="66" y="76" width="2" height="8" rx="1" fill="#004B5A" />

          {/* Neck */}
          <rect x="40" y="54" width="16" height="16" rx="7" fill="#E8B89A" />
          <path d="M40 59C43 63 53 63 56 59V64C53 68 43 68 40 64V59Z" fill="#D9A180" />

          {/* Ears */}
          <circle cx="29" cy="41" r="4.5" fill="#E8B89A" />
          <circle cx="67" cy="41" r="4.5" fill="#E8B89A" />

          {/* Hair back */}
          <path
            d="M27 36C27 20 36 14 48 14C60 14 69 20 69 36C69 40 67 42 66 36C64 26 57 22 48 22C39 22 32 26 30 36C29 42 27 40 27 36Z"
            fill="#1D3549"
          />

          {/* Face */}
          <path
            d="M30 38C30 26 38 20 48 20C58 20 66 26 66 38C66 51 58 60 48 60C38 60 30 51 30 38Z"
            fill="#F2C7AA"
          />

          {/* Hair top wave */}
          <path
            d="M29 35C30 21 39 14 49 15C59 16 66 22 67 34C63 27 56 24 47 25C39 25.5 33 29 29 35Z"
            fill="#1D3549"
          />

          {/* Soft cheeks */}
          <ellipse cx="37" cy="45" rx="3.2" ry="1.8" fill="#E59E88" opacity="0.45" />
          <ellipse cx="59" cy="45" rx="3.2" ry="1.8" fill="#E59E88" opacity="0.45" />

          {/* Eyebrows */}
          <path d="M36 35.5C37.8 34.2 40.5 34.2 42.5 35.2" stroke="#1D3549" strokeWidth="1.9" strokeLinecap="round" />
          <path d="M53.5 35.2C55.5 34.2 58.2 34.2 60 35.5" stroke="#1D3549" strokeWidth="1.9" strokeLinecap="round" />

          {/* Eyes */}
          <circle cx="39.5" cy="40.5" r="2.3" fill="#102C4A" />
          <circle cx="56.5" cy="40.5" r="2.3" fill="#102C4A" />
          <circle cx="40.3" cy="39.7" r="0.8" fill="#FFFFFF" />
          <circle cx="57.3" cy="39.7" r="0.8" fill="#FFFFFF" />

          {/* Nose */}
          <path d="M48 41.5V46.5C48 47.4 47 48 46.2 48" stroke="#CF9777" strokeWidth="1.5" strokeLinecap="round" />

          {/* Friendly warm smile */}
          <path
            d="M42.5 51.5C44.5 54.4 51.5 54.4 53.5 51.5"
            stroke="#8B4E40"
            strokeWidth="2"
            strokeLinecap="round"
          />

          {/* Stethoscope tubing */}
          <path
            d="M36 62C33 69 32 76 35 81"
            stroke="#073B4C"
            strokeWidth="3"
            strokeLinecap="round"
          />
          <path
            d="M60 62C63 69 64 76 60 80"
            stroke="#073B4C"
            strokeWidth="3"
            strokeLinecap="round"
          />
          {/* Stethoscope chest piece */}
          <circle cx="35" cy="82.5" r="5" fill="#DCE9F0" stroke="#009C9A" strokeWidth="2.2" />
          <circle cx="35" cy="82.5" r="1.8" fill="#073B4C" />
          {/* Earpiece accent */}
          <circle cx="60" cy="80.5" r="2.4" fill="#36D6D0" />
        </g>

        {/* Crisp outer ring */}
        <circle
          cx="48"
          cy="48"
          r="45.5"
          stroke="#36D6D0"
          strokeOpacity="0.65"
          strokeWidth="2"
        />
      </svg>

      {showStatusDot ? (
        <span className="doc-status-dot" aria-hidden="true" />
      ) : null}
    </span>
  )
}
