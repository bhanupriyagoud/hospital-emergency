import hospitalBuildingImg from '../assets/hospital-building.jpg'
import { HospitalLogo } from './HospitalLogo.tsx'
import { ActivityIcon, HeartPulseIcon, LayersIcon } from './Icons.tsx'

const FEATURE_HIGHLIGHTS = [
  {
    title: 'Real-Time Coordination',
    description: 'Manage emergency resources instantly.',
    Icon: ActivityIcon,
  },
  {
    title: 'Smart Resource Allocation',
    description: 'Optimize beds, staff and equipment.',
    Icon: LayersIcon,
  },
  {
    title: 'Better Patient Care',
    description: 'Right care, right time.',
    Icon: HeartPulseIcon,
  },
] as const

const ECG_PATH =
  'M0 32 H72 L86 32 L96 18 L108 46 L118 8 L130 52 L140 24 L149 32 H255 L269 32 L279 20 L290 44 L300 10 L312 50 L322 25 L331 32 H450 L464 32 L474 18 L486 46 L496 8 L508 52 L518 24 L527 32 H640'

export function LoginBrandPanel() {
  return (
    <aside
      className="login-brand-panel"
      aria-label="Hospital Emergency Resource Coordination overview"
    >
      <div className="brand-panel-aurora" aria-hidden="true" />
      <div className="brand-panel-grid" aria-hidden="true" />

      <div className="brand-panel-inner">
        <header className="brand-panel-header">
          <HospitalLogo size="lg" variant="dark" />
          <div className="brand-panel-titles">
            <h1 className="brand-panel-heading">
              Hospital Emergency Resource Coordination
            </h1>
            <p className="brand-panel-tagline">Together for Better Care.</p>
          </div>
        </header>

        <figure className="brand-hospital-frame">
          <img
            src={hospitalBuildingImg}
            alt="Modern illuminated hospital emergency medical center at twilight"
            className="brand-hospital-image"
          />
          <div className="brand-hospital-overlay" aria-hidden="true" />
        </figure>

        <ul className="brand-features" aria-label="Platform highlights">
          {FEATURE_HIGHLIGHTS.map(({ title, description, Icon }) => (
            <li key={title} className="brand-feature-item">
              <div className="brand-feature-icon" aria-hidden="true">
                <Icon size={20} />
              </div>
              <div className="brand-feature-copy">
                <h2 className="brand-feature-title">{title}</h2>
                <p className="brand-feature-desc">{description}</p>
              </div>
            </li>
          ))}
        </ul>

        <div className="brand-ecg-wrap" aria-hidden="true">
          <svg
            className="brand-ecg-svg"
            viewBox="0 0 640 60"
            preserveAspectRatio="none"
            fill="none"
          >
            <path
              className="brand-ecg-base"
              d={ECG_PATH}
              stroke="rgba(54, 214, 208, 0.22)"
              strokeWidth="1.6"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
            <path
              className="brand-ecg-pulse"
              d={ECG_PATH}
              stroke="#36D6D0"
              strokeWidth="2.1"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
        </div>

        <footer className="brand-panel-footer">
          Advanced Emergency Management System &ndash; Hospital Operations Command
          Centre.
        </footer>
      </div>
    </aside>
  )
}
