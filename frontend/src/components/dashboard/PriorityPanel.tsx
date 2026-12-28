import type { PriorityBreakdownItem, PriorityLevel } from '../../types/api.ts'

const PRIORITY_STYLES: Record<PriorityLevel, { color: string; softBg: string }> = {
  P1: { color: '#DC2626', softBg: '#FEE2E2' },
  P2: { color: '#D97706', softBg: '#FEF3C7' },
  P3: { color: '#009C9A', softBg: '#E0F7F6' },
  P4: { color: '#2563EB', softBg: '#DBEAFE' },
}

interface PriorityPanelProps {
  items: readonly PriorityBreakdownItem[]
}

export function PriorityPanel({ items }: PriorityPanelProps) {
  const totalCases = items.reduce((sum, item) => sum + item.count, 0)

  return (
    <section className="dash-panel" aria-labelledby="panel-priority-title">
      <header className="dash-panel-header">
        <div>
          <h2 id="panel-priority-title" className="dash-panel-title">
            Emergency Cases by Priority
          </h2>
          <p className="dash-panel-sub">
            Triage distribution (P1&ndash;P4) &middot; {totalCases} active cases
          </p>
        </div>
      </header>

      {totalCases > 0 ? (
        <div
          className="priority-stack-bar"
          role="img"
          aria-label={`Priority breakdown: ${items.map((i) => `${i.level} ${i.count}`).join(', ')}`}
        >
          {items.map((item) => (
            <div
              key={item.level}
              className="priority-stack-seg"
              style={{
                width: `${item.percentage}%`,
                backgroundColor: PRIORITY_STYLES[item.level].color,
              }}
              title={`${item.level} ${item.label}: ${item.count} (${item.percentage}%)`}
            />
          ))}
        </div>
      ) : (
        <p className="queue-empty" style={{ padding: '0.6rem 0 0.9rem' }}>
          No active emergency cases recorded in the database.
        </p>
      )}

      <ul className="priority-list">
        {items.map((item) => {
          const style = PRIORITY_STYLES[item.level]
          return (
            <li key={item.level} className="priority-row">
              <div className="priority-row-left">
                <span
                  className="priority-badge"
                  style={{
                    color: style.color,
                    backgroundColor: style.softBg,
                  }}
                >
                  {item.level}
                </span>
                <div>
                  <p className="priority-name">{item.label}</p>
                  <p className="priority-target">Target: {item.target_wait}</p>
                </div>
              </div>

              <div className="priority-row-right">
                <span className="priority-count">{item.count}</span>
                <span className="priority-pct">{item.percentage}%</span>
              </div>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
