import type { StaffGroupResponse } from '../../types/api.ts'

interface StaffPanelProps {
  groups: readonly StaffGroupResponse[]
}

export function StaffPanel({ groups }: StaffPanelProps) {
  const totalOnDuty = groups.reduce((sum, g) => sum + g.on_duty, 0)
  const totalRoster = groups.reduce((sum, g) => sum + g.total, 0)

  return (
    <section className="dash-panel" aria-labelledby="panel-staff-title">
      <header className="dash-panel-header">
        <div>
          <h2 id="panel-staff-title" className="dash-panel-title">
            Staff Availability
          </h2>
          <p className="dash-panel-sub">
            {totalOnDuty} / {totalRoster} clinicians on active shift
          </p>
        </div>
      </header>

      {groups.length === 0 ? (
        <p className="queue-empty">
          No staff roster records found in the database.
        </p>
      ) : (
        <ul className="staff-list">
          {groups.map((group) => {
            const pct =
              group.total > 0
                ? Math.round((group.on_duty / group.total) * 100)
                : 0
            return (
              <li key={group.id} className="staff-row">
                <div className="staff-row-info">
                  <p className="staff-role">{group.role}</p>
                  <p className="staff-unit">
                    {group.unit}
                    {group.on_break > 0 ? ` · ${group.on_break} on break` : ''}
                  </p>
                </div>

                <div className="staff-meter">
                  <div className="staff-bar-track" aria-hidden="true">
                    <div
                      className="staff-bar-fill"
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                  <span className="staff-count">
                    <strong>{group.on_duty}</strong>/{group.total}
                  </span>
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
