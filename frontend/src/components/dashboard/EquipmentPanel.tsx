import type { EquipmentItemResponse } from '../../types/api.ts'

interface EquipmentPanelProps {
  items: readonly EquipmentItemResponse[]
}

export function EquipmentPanel({ items }: EquipmentPanelProps) {
  return (
    <section className="dash-panel" aria-labelledby="panel-equipment-title">
      <header className="dash-panel-header">
        <div>
          <h2 id="panel-equipment-title" className="dash-panel-title">
            Equipment Availability
          </h2>
          <p className="dash-panel-sub">
            Ready, in use, and maintenance equipment summary
          </p>
        </div>
      </header>

      {items.length === 0 ? (
        <p className="queue-empty">
          No equipment records found in the database.
        </p>
      ) : (
        <div className="equip-grid">
          {items.map((item) => {
            const readyPct =
              item.total > 0 ? Math.round((item.available / item.total) * 100) : 0
            const usePct =
              item.total > 0 ? Math.round((item.in_use / item.total) * 100) : 0
            return (
              <article key={item.id} className="equip-card">
                <div className="equip-card-top">
                  <h3 className="equip-name">{item.name}</h3>
                  <span className="equip-ready-badge">
                    {item.available} ready
                  </span>
                </div>

                <div className="equip-bar" aria-hidden="true">
                  <div
                    className="equip-bar-ready"
                    style={{ width: `${readyPct}%` }}
                  />
                  <div
                    className="equip-bar-use"
                    style={{ width: `${usePct}%` }}
                  />
                </div>

                <p className="equip-meta">
                  <span>In use: {item.in_use}</span>
                  <span>Maint: {item.maintenance}</span>
                  <span>Total: {item.total}</span>
                </p>
              </article>
            )
          })}
        </div>
      )}
    </section>
  )
}
