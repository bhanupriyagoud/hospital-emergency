import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { ApiError } from '../../services/api.ts'
import {
  buildActiveResourceMaps,
  fetchResourceBundles,
} from '../../services/resourceBundleService.ts'
import { fetchStaffRoster, updateStaffMember } from '../../services/staffService.ts'
import type {
  HospitalRole,
  ResourceBundleResponse,
  StaffAvailabilityStatus,
  StaffMemberResponse,
  StaffSummaryResponse,
} from '../../types/api.ts'

interface StaffAvailabilityPanelProps {
  userRole: HospitalRole
  refreshToken: number
  onDataChanged: () => void
}

const AVAILABILITY_CHOICES: ReadonlyArray<{ value: StaffAvailabilityStatus; label: string }> = [
  { value: 'on_duty', label: 'On Duty' },
  { value: 'off_duty', label: 'Off Duty' },
  { value: 'on_leave', label: 'On Leave' },
  { value: 'available', label: 'Available' },
  { value: 'on_break', label: 'On Break' },
  { value: 'unavailable', label: 'Unavailable' },
]

export function StaffAvailabilityPanel({
  userRole,
  refreshToken,
  onDataChanged,
}: StaffAvailabilityPanelProps) {
  const isAdmin = userRole === 'administrator'
  const [summary, setSummary] = useState<StaffSummaryResponse | null>(null)
  const [items, setItems] = useState<StaffMemberResponse[]>([])
  const [bundles, setBundles] = useState<ResourceBundleResponse[]>([])
  const [shiftDrafts, setShiftDrafts] = useState<Record<string, string>>({})
  const [busyId, setBusyId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  const reload = useCallback((msg?: string) => {
    if (msg) setNotice(msg)
    setTick((t) => t + 1)
    onDataChanged()
  }, [onDataChanged])

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      fetchStaffRoster({}, controller.signal),
      fetchResourceBundles({}, controller.signal).catch(() => []),
    ])
      .then(([res, bundleRows]) => {
        setError(null)
        setSummary(res.summary)
        setItems(res.items)
        setBundles(Array.isArray(bundleRows) ? bundleRows : [])
        const drafts: Record<string, string> = {}
        res.items.forEach((m) => {
          drafts[m.id] = m.shift_details ?? ''
        })
        setShiftDrafts(drafts)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load staff availability.')
      })
    return () => controller.abort()
  }, [tick, refreshToken])

  const bundleMaps = useMemo(() => buildActiveResourceMaps(bundles), [bundles])
  const reservedStaffCount = items.filter((m) => bundleMaps.byStaffId.has(m.id)).length

  const updateMember = async (
    m: StaffMemberResponse,
    payload: { availability_status?: StaffAvailabilityStatus; shift_details?: string },
  ) => {
    setBusyId(m.id)
    setError(null)
    try {
      const updated = await updateStaffMember(m.id, payload)
      reload(`Saved availability / shift for ${updated.full_name} (${updated.availability_label}).`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update staff availability.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <div className="dash-module-view">
      {error ? <AlertBanner variant="error" title="Availability error" message={error} /> : null}
      {notice ? <AlertBanner variant="notice" title="Saved" message={notice} /> : null}

      <section className="dash-panel">
        <header className="dash-panel-header">
          <div>
            <h2 className="dash-panel-title">Staff Duty Availability &amp; Schedules</h2>
            <p className="dash-panel-sub">
              Duty availability (On Duty, Off Duty, On Leave) is tracked separately from Account Approval Status
            </p>
          </div>
        </header>

        <div className="eq-kpi-grid" style={{ marginBottom: '1rem' }}>
          <div className="eq-kpi-card eq-kpi-card--available">
            <div className="eq-kpi-label">On Duty</div>
            <div className="eq-kpi-value">{summary?.on_duty_count ?? 0}</div>
          </div>
          <div className="eq-kpi-card">
            <div className="eq-kpi-label">Off Duty</div>
            <div className="eq-kpi-value">{summary?.off_duty_count ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--maintenance">
            <div className="eq-kpi-label">On Leave</div>
            <div className="eq-kpi-value">{summary?.on_leave_count ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--in_use">
            <div className="eq-kpi-label">Eligible for Duty</div>
            <div className="eq-kpi-value">{summary?.eligible_for_duty_count ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--reserved">
            <div className="eq-kpi-label">Reserved in Bundles</div>
            <div className="eq-kpi-value">{reservedStaffCount}</div>
          </div>
        </div>

        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Staff ID</th>
                <th>Name</th>
                <th>Department</th>
                <th>Account Status</th>
                <th>Availability</th>
                <th>Shift Schedule</th>
              </tr>
            </thead>
            <tbody>
              {items.map((m) => {
                const reservedBundle = bundleMaps.byStaffId.get(m.id)
                return (
                <tr key={m.id}>
                  <td className="queue-id">{m.staff_code}</td>
                  <td>
                    <strong>{m.full_name}</strong>
                    <div className="eq-device-meta">{m.role_label}</div>
                  </td>
                  <td>{m.department ?? 'Unassigned'}</td>
                  <td>
                    <span className={`staff-pill staff-pill--${m.approval_status}`}>
                      {m.approval_label}
                    </span>
                  </td>
                  <td>
                    {reservedBundle ? (
                      <div>
                        <span
                          className={`staff-bundle-badge staff-bundle-badge--${reservedBundle.status}`}
                        >
                          {reservedBundle.status === 'confirmed'
                            ? `Assigned (${reservedBundle.bundle_code})`
                            : `Reserved (${reservedBundle.bundle_code})`}
                        </span>
                        <div className="eq-device-meta">Base: {m.availability_label}</div>
                      </div>
                    ) : isAdmin ? (
                      <select
                        className={`staff-avail-select staff-avail-select--${m.availability_status}`}
                        value={m.availability_status}
                        disabled={busyId === m.id}
                        onChange={(e) =>
                          void updateMember(m, {
                            availability_status: e.target.value as StaffAvailabilityStatus,
                          })
                        }
                      >
                        {AVAILABILITY_CHOICES.map((c) => (
                          <option
                            key={c.value}
                            value={c.value}
                            disabled={
                              !m.eligible_for_duty &&
                              (c.value === 'on_duty' || c.value === 'available')
                            }
                          >
                            {c.label}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <span className={`staff-pill staff-pill--${m.availability_status}`}>
                        {m.availability_label}
                      </span>
                    )}
                  </td>
                  <td>
                    {isAdmin ? (
                      <div style={{ display: 'flex', gap: '0.35rem', alignItems: 'center' }}>
                        <input
                          className="form-input"
                          placeholder="e.g. Day Shift 07:00–15:00"
                          value={shiftDrafts[m.id] ?? ''}
                          onChange={(e) =>
                            setShiftDrafts((prev) => ({ ...prev, [m.id]: e.target.value }))
                          }
                          style={{ minWidth: 165 }}
                        />
                        <button
                          type="button"
                          className="eq-card-btn"
                          disabled={busyId === m.id}
                          onClick={() =>
                            void updateMember(m, { shift_details: shiftDrafts[m.id] ?? '' })
                          }
                        >
                          Save
                        </button>
                      </div>
                    ) : (
                      m.shift_details ?? 'Not assigned'
                    )}
                  </td>
                </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
