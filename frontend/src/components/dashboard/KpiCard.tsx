import {
  ActivityIcon,
  ArrowLeftRightIcon,
  BedIcon,
  ClockIcon,
} from '../Icons.tsx'

export interface KpiCardData {
  id: 'active' | 'waiting' | 'beds' | 'transfers'
  label: string
  value: string
  meta: string
  trend: string
  tone: 'teal' | 'amber' | 'blue' | 'navy'
}

const KPI_ICONS = {
  active: ActivityIcon,
  waiting: ClockIcon,
  beds: BedIcon,
  transfers: ArrowLeftRightIcon,
} as const

interface KpiCardProps {
  kpi: KpiCardData
}

export function KpiCard({ kpi }: KpiCardProps) {
  const Icon = KPI_ICONS[kpi.id]

  return (
    <article className={`dash-kpi-card dash-kpi-card--${kpi.tone}`}>
      <div className="dash-kpi-top">
        <div
          className={`dash-kpi-icon dash-kpi-icon--${kpi.tone}`}
          aria-hidden="true"
        >
          <Icon size={20} />
        </div>
        <span className={`dash-kpi-trend dash-kpi-trend--${kpi.tone}`}>
          {kpi.trend}
        </span>
      </div>

      <p className="dash-kpi-label">{kpi.label}</p>
      <p className="dash-kpi-value">{kpi.value}</p>
      <p className="dash-kpi-meta">{kpi.meta}</p>
    </article>
  )
}
