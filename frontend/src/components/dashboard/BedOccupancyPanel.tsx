import type { DepartmentOccupancyItem } from '../../types/api.ts'

interface BedOccupancyPanelProps {
  departments: readonly DepartmentOccupancyItem[]
}

export function BedOccupancyPanel({ departments }: BedOccupancyPanelProps) {
  return (
    <section className="dash-panel" aria-labelledby="panel-beds-title">
      <header className="dash-panel-header">
        <div>
          <h2 id="panel-beds-title" className="dash-panel-title">
            Bed Occupancy by Department
          </h2>
          <p className="dash-panel-sub">
            Live department capacity and available beds
          </p>
        </div>
      </header>

      {departments.length === 0 ? (
        <p className="queue-empty">
          No department bed records found in the database.
        </p>
      ) : (
        <ul className="occupancy-list">
          {departments.map((dept) => {
            const pct =
              dept.total > 0
                ? Math.round((dept.occupied / dept.total) * 100)
                : 0
            return (
              <li key={dept.id} className="occupancy-item">
                <div className="occupancy-row-top">
                  <span className="occupancy-dept">{dept.department}</span>
                  <span className="occupancy-nums">
                    <strong>{dept.occupied}</strong>/{dept.total}
                    <span
                      className={`occupancy-status occupancy-status--${dept.status}`}
                    >
                      {dept.available} open
                    </span>
                  </span>
                </div>

                <div
                  className="occupancy-track"
                  role="progressbar"
                  aria-label={`${dept.department} occupancy`}
                  aria-valuenow={pct}
                  aria-valuemin={0}
                  aria-valuemax={100}
                >
                  <div
                    className={`occupancy-fill occupancy-fill--${dept.status}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
