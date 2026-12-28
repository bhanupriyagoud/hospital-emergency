import { useMemo, useState } from 'react'
import {
  ActivityIcon,
  AlertIcon,
  CheckCircleIcon,
  InfoIcon,
} from '../Icons.tsx'
import type { ActivityEventResponse } from '../../types/api.ts'

const TONE_ICONS = {
  critical: AlertIcon,
  warning: ActivityIcon,
  success: CheckCircleIcon,
  info: InfoIcon,
} as const

function formatRelativeTime(isoString: string): string {
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return isoString
  const diffMin = Math.max(0, Math.floor((Date.now() - date.getTime()) / 60000))
  if (diffMin < 1) return 'Just now'
  if (diffMin < 60) return `${diffMin} min ago`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr} hr ago`
  return date.toLocaleString()
}

interface ActivityPanelProps {
  events: readonly ActivityEventResponse[]
}

export function ActivityPanel({ events }: ActivityPanelProps) {
  const [categoryFilter, setCategoryFilter] = useState('ALL')
  const [query, setQuery] = useState('')

  const categories = useMemo(
    () => Array.from(new Set(events.map((e) => e.category))).sort(),
    [events],
  )

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase()
    return events.filter((e) => {
      if (categoryFilter !== 'ALL' && e.category !== categoryFilter) return false
      if (!q) return true
      return (
        e.summary.toLowerCase().includes(q) ||
        e.category.toLowerCase().includes(q) ||
        e.actor.toLowerCase().includes(q)
      )
    })
  }, [events, categoryFilter, query])

  return (
    <section className="dash-panel" aria-labelledby="panel-activity-title">
      <header className="dash-panel-header dash-panel-header--wrap">
        <div>
          <h2 id="panel-activity-title" className="dash-panel-title">
            Audit Logs &amp; Operational Activity
          </h2>
          <p className="dash-panel-sub">
            Chronological log of administrative and clinical operations
          </p>
        </div>

        {events.length > 0 ? (
          <div className="queue-controls">
            <input
              type="text"
              className="queue-dept-select"
              placeholder="Search logs..."
              aria-label="Search audit logs"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
            <select
              className="queue-dept-select"
              aria-label="Filter logs by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
            >
              <option value="ALL">All Categories</option>
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat}
                </option>
              ))}
            </select>
          </div>
        ) : null}
      </header>

      {filtered.length === 0 ? (
        <p className="queue-empty">
          {events.length === 0
            ? 'No operational activity events recorded yet.'
            : 'No log entries match your current filter.'}
        </p>
      ) : (
        <ul className="activity-list">
          {filtered.map((event) => {
            const Icon = TONE_ICONS[event.tone]
            return (
              <li key={event.id} className="activity-item">
                <div
                  className={`activity-icon activity-icon--${event.tone}`}
                  aria-hidden="true"
                >
                  <Icon size={16} />
                </div>
                <div className="activity-body">
                  <p className="activity-summary">{event.summary}</p>
                  <p className="activity-meta">
                    <span className="activity-tag">{event.category}</span>
                    <span>{event.actor}</span>
                    <span>&middot;</span>
                    <span>{formatRelativeTime(event.created_at)}</span>
                  </p>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
