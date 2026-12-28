import type { CSSProperties } from 'react'

interface CrossShape {
  className: string
  size: number
  rotation: number
}

const DECOR_CROSSES: readonly CrossShape[] = [
  { className: 'decor-cross decor-cross--1', size: 68, rotation: -8 },
  { className: 'decor-cross decor-cross--2', size: 42, rotation: 12 },
  { className: 'decor-cross decor-cross--3', size: 84, rotation: 6 },
  { className: 'decor-cross decor-cross--4', size: 32, rotation: -14 },
  { className: 'decor-cross decor-cross--5', size: 54, rotation: 10 },
  { className: 'decor-cross decor-cross--6', size: 26, rotation: -6 },
]

export function LoginBackgroundDecor() {
  return (
    <div className="login-decor" aria-hidden="true">
      <div className="decor-orb decor-orb--top" />
      <div className="decor-orb decor-orb--bottom" />
      {DECOR_CROSSES.map((cross) => (
        <svg
          key={cross.className}
          className={cross.className}
          width={cross.size}
          height={cross.size}
          viewBox="0 0 64 64"
          fill="none"
          style={
            { '--cross-rot': `${cross.rotation}deg` } as CSSProperties
          }
        >
          <path
            d="M24 6C24 4.34315 25.3431 3 27 3H37C38.6569 3 40 4.34315 40 6V24H58C59.6569 24 61 25.3431 61 27V37C61 38.6569 59.6569 40 58 40H40V58C40 59.6569 38.6569 61 37 61H27C25.3431 61 24 59.6569 24 58V40H6C4.34315 40 3 38.6569 3 37V27C3 25.3431 4.34315 24 6 24H24V6Z"
            fill="currentColor"
          />
        </svg>
      ))}
    </div>
  )
}
