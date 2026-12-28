import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { Link } from '../../router/Link.tsx'
import { ROUTES } from '../../router/router.ts'
import { ApiError } from '../../services/api.ts'
import {
  createDepartment,
  fetchDepartments,
  updateDepartment,
} from '../../services/bedService.ts'
import type {
  DepartmentOccupancyDetailResponse,
  HospitalRole,
} from '../../types/api.ts'

interface DepartmentManagementPanelProps {
  userRole: HospitalRole
  refreshToken: number
  onDataChanged: () => void
}

export function DepartmentManagementPanel({
  userRole,
  refreshToken,
  onDataChanged,
}: DepartmentManagementPanelProps) {
  const isAdmin = userRole === 'administrator'
  const [departments, setDepartments] = useState<DepartmentOccupancyDetailResponse[]>([])
  const [code, setCode] = useState('')
  const [name, setName] = useState('')
  const [editingId, setEditingId] = useState<string | null>(null)
  const [editCode, setEditCode] = useState('')
  const [editName, setEditName] = useState('')
  const [busy, setBusy] = useState(false)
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
    fetchDepartments(controller.signal)
      .then((rows) => {
        setError(null)
        setDepartments(rows)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load departments.')
      })
    return () => controller.abort()
  }, [tick, refreshToken])

  if (!isAdmin) {
    return (
      <section className="dash-panel">
        <AlertBanner
          variant="warning"
          title="Administrator access required"
          message="You don't have permission to access this section."
        />
        <div style={{ marginTop: '0.85rem' }}>
          <Link to={ROUTES.dashboard} className="eq-card-btn eq-card-btn--primary">
            Return to Dashboard
          </Link>
        </div>
      </section>
    )
  }

  const handleAdd = async (e: FormEvent) => {
    e.preventDefault()
    if (!code.trim() || !name.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      const created = await createDepartment({ code: code.trim(), name: name.trim() })
      setCode('')
      setName('')
      reload(`Created department ${created.name} (${created.code}).`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not add department.')
    } finally {
      setBusy(false)
    }
  }

  const handleSaveEdit = async (deptId: string) => {
    setBusy(true)
    setError(null)
    try {
      const updated = await updateDepartment(deptId, {
        code: editCode.trim(),
        name: editName.trim(),
      })
      setEditingId(null)
      reload(`Updated department ${updated.name} (${updated.code}).`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update department.')
    } finally {
      setBusy(false)
    }
  }

  const handleToggleActive = async (d: DepartmentOccupancyDetailResponse) => {
    setBusy(true)
    setError(null)
    try {
      const nextActive = !(d.is_active ?? true)
      await updateDepartment(d.id, { is_active: nextActive })
      reload(`Department ${d.name} marked as ${nextActive ? 'Active' : 'Inactive'}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update department status.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="dash-module-view">
      {error ? <AlertBanner variant="error" title="Department error" message={error} /> : null}
      {notice ? <AlertBanner variant="notice" title="Updated" message={notice} /> : null}

      <section className="dash-panel">
        <header className="dash-panel-header">
          <div>
            <h2 className="dash-panel-title">Hospital Departments &amp; Capacity</h2>
            <p className="dash-panel-sub">
              Add, edit, activate, or deactivate departments and track beds and assigned staff
            </p>
          </div>
        </header>

        <form className="bed-mini-form" onSubmit={handleAdd} style={{ marginBottom: '1rem' }}>
          <input
            className="form-input"
            placeholder="Code (e.g. TRAUMA)"
            value={code}
            onChange={(e) => setCode(e.target.value)}
            required
          />
          <input
            className="form-input"
            placeholder="Department name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            required
          />
          <button type="submit" className="btn-primary bed-add-btn" disabled={busy}>
            + Add Department
          </button>
        </form>

        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Code</th>
                <th>Department</th>
                <th>Status</th>
                <th>Beds (Avail / Total)</th>
                <th>Occupancy</th>
                <th>Staff (On Duty / Total)</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {departments.map((d) => {
                const active = d.is_active ?? true
                const isEditing = editingId === d.id
                return (
                  <tr key={d.id}>
                    <td className="queue-id">
                      {isEditing ? (
                        <input
                          className="form-input"
                          value={editCode}
                          onChange={(e) => setEditCode(e.target.value)}
                          style={{ maxWidth: 96 }}
                        />
                      ) : (
                        d.code
                      )}
                    </td>
                    <td>
                      {isEditing ? (
                        <input
                          className="form-input"
                          value={editName}
                          onChange={(e) => setEditName(e.target.value)}
                        />
                      ) : (
                        <strong>{d.name}</strong>
                      )}
                    </td>
                    <td>
                      <span className={`staff-pill staff-pill--${active ? 'approved' : 'inactive'}`}>
                        {active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td>{d.available_beds} / {d.total_beds}</td>
                    <td>{d.occupancy_percentage}%</td>
                    <td>{d.on_duty_staff_count ?? 0} / {d.staff_count ?? 0}</td>
                    <td>
                      <div className="eq-card-actions" style={{ marginTop: 0 }}>
                        {isEditing ? (
                          <>
                            <button
                              type="button"
                              className="eq-card-btn eq-card-btn--primary"
                              disabled={busy}
                              onClick={() => void handleSaveEdit(d.id)}
                            >
                              Save
                            </button>
                            <button
                              type="button"
                              className="eq-card-btn"
                              onClick={() => setEditingId(null)}
                            >
                              Cancel
                            </button>
                          </>
                        ) : (
                          <>
                            <button
                              type="button"
                              className="eq-card-btn"
                              onClick={() => {
                                setEditingId(d.id)
                                setEditCode(d.code)
                                setEditName(d.name)
                              }}
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              className="eq-card-btn"
                              disabled={busy}
                              onClick={() => void handleToggleActive(d)}
                            >
                              {active ? 'Deactivate' : 'Activate'}
                            </button>
                          </>
                        )}
                      </div>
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
