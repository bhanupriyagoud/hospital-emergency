import { CrossPulseIcon } from './Icons.tsx'

export function BrandMark() {
  return (
    <div className="brand-mark">
      <div className="brand-icon">
        <CrossPulseIcon size={22} />
      </div>
      <div className="brand-text">
        <span className="brand-name">MedCoord</span>
        <span className="brand-subtitle">
          Hospital Emergency Resource Coordination
        </span>
      </div>
    </div>
  )
}
