import { useCallback, useEffect, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { ApiError } from '../../services/api.ts'
import {
  approveEquipmentRequest,
  assignDeviceForRequest,
  cancelEquipmentRequest,
  fetchEquipmentDevices,
  fetchEquipmentRequests,
  rejectEquipmentRequest,
} from '../../services/equipmentService.ts'
import type {
  EquipmentDeviceResponse,
  EquipmentRequestResponse,
  HospitalRole,
} from '../../types/api.ts'

interface EquipmentRequestsSectionProps {
  userRole: HospitalRole
  refreshToken: number
  onDataChanged: () => void
}

function fmtDT(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function EquipmentRequestsSection({
  userRole,
  refreshToken,
  onDataChanged,
}: EquipmentRequestsSectionProps) {
  const isAdmin = userRole === 'administrator'
  const canAssign =
    isAdmin ||
    userRole === 'emergency_coordinator' ||
    userRole === 'physician' ||
    userRole === 'triage_nurse' ||
    userRole === 'supply_manager'

  const [scope, setScope] = useState<'mine' | 'all'>(isAdmin ? 'all' : 'mine')
  const [requests, setRequests] = useState<EquipmentRequestResponse[]>([])
  const [availableDevices, setAvailableDevices] = useState<EquipmentDeviceResponse[]>([])
  const [assigningReqId, setAssigningReqId] = useState<string | null>(null)
  const [chosenDeviceId, setChosenDeviceId] = useState('')
  const [loading, setLoading] = useState(true)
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
      fetchEquipmentRequests({ mine_only: scope === 'mine' }, controller.signal),
      fetchEquipmentDevices({ status: 'available' }, controller.signal),
    ])
      .then(([reqs, devs]) => {
        setRequests(reqs)
        setAvailableDevices(devs)
        setError(null)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load equipment requests.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [scope, tick, refreshToken])

  const handleReview = async (req: EquipmentRequestResponse, action: 'approve' | 'reject' | 'cancel') => {
    setBusyId(req.id)
    setError(null)
    try {
      if (action === 'approve') {
        await approveEquipmentRequest(req.id, 'Approved by Administrator.')
        reload(`Approved request ${req.request_code}.`)
      } else if (action === 'reject') {
        await rejectEquipmentRequest(req.id, 'Rejected by Administrator.')
        reload(`Rejected request ${req.request_code}.`)
      } else {
        await cancelEquipmentRequest(req.id)
        reload(`Cancelled request ${req.request_code}.`)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Request action failed.')
    } finally {
      setBusyId(null)
    }
  }

  const handleAssignDevice = async (req: EquipmentRequestResponse) => {
    if (!chosenDeviceId) return
    setBusyId(req.id)
    setError(null)
    try {
      await assignDeviceForRequest(req.id, {
        device_id: chosenDeviceId,
        patient_code: req.patient_code ?? undefined,
      })
      setAssigningReqId(null)
      setChosenDeviceId('')
      reload(`Assigned device for request ${req.request_code}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not assign equipment.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <section className="dash-panel" aria-labelledby="eq-requests-title">
      <header className="dash-panel-header">
        <div>
          <h2 id="eq-requests-title" className="dash-panel-title">
            {isAdmin && scope === 'all' ? 'All Equipment Requests (Admin)' : 'My Equipment Requests'}
          </h2>
          <p className="dash-panel-sub">
            Track Pending, Approved, Rejected, Assigned, Returned, and Cancelled equipment requests
          </p>
        </div>

        <div className="eq-section-tabs">
          <button
            type="button"
            className={`eq-tab-btn${scope === 'mine' ? ' eq-tab-btn--active' : ''}`}
            onClick={() => setScope('mine')}
          >
            My Requests
          </button>
          {isAdmin ? (
            <button
              type="button"
              className={`eq-tab-btn${scope === 'all' ? ' eq-tab-btn--active' : ''}`}
              onClick={() => setScope('all')}
            >
              All Requests (Admin)
            </button>
          ) : null}
        </div>
      </header>

      {error ? <AlertBanner variant="error" title="Request error" message={error} /> : null}
      {notice ? <AlertBanner variant="notice" title="Updated" message={notice} /> : null}

      {loading ? (
        <p className="queue-empty">Loading equipment requests&hellip;</p>
      ) : requests.length === 0 ? (
        <p className="queue-empty">
          No equipment requests found. Click any card in the Hospital Equipment Gallery below to check availability or submit a request.
        </p>
      ) : (
        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Request ID</th>
                <th>Equipment</th>
                <th>Qty / Dept</th>
                <th>Requested By</th>
                <th>Patient / Device</th>
                <th>Status</th>
                <th>Requested At</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((r) => {
                const busy = busyId === r.id
                const matchingAvail = availableDevices.filter((d) =>
                  d.category.toLowerCase().includes(r.category.toLowerCase().replace(/s$/, '')),
                )
                return (
                  <tr key={r.id}>
                    <td><span className="eq-device-code">{r.request_code}</span></td>
                    <td>
                      <strong>{r.category}</strong>
                      <div className="eq-device-meta">{r.purpose}</div>
                    </td>
                    <td>{r.requested_quantity} &middot; {r.department}</td>
                    <td>{r.requested_by_name}</td>
                    <td>
                      {r.patient_code ?? 'Dept.'}
                      {r.assigned_device_codes ? (
                        <div className="eq-device-meta">Unit: {r.assigned_device_codes}</div>
                      ) : null}
                    </td>
                    <td>
                      <span className={`eq-req-pill eq-req-pill--${r.status}`}>
                        {r.status_label}
                      </span>
                    </td>
                    <td>{fmtDT(r.created_at)}</td>
                    <td>
                      <div className="eq-card-actions" style={{ marginTop: 0 }}>
                        {isAdmin && r.status === 'pending' ? (
                          <>
                            <button type="button" className="eq-card-btn eq-card-btn--primary" disabled={busy} onClick={() => void handleReview(r, 'approve')}>
                              Approve
                            </button>
                            <button type="button" className="eq-card-btn" disabled={busy} onClick={() => void handleReview(r, 'reject')}>
                              Reject
                            </button>
                          </>
                        ) : null}
                        {canAssign && r.status === 'approved' ? (
                          assigningReqId === r.id ? (
                            <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                              <select className="form-select" style={{ minHeight: 30, padding: '0.2rem 0.4rem', fontSize: '0.75rem' }} value={chosenDeviceId} onChange={(e) => setChosenDeviceId(e.target.value)}>
                                <option value="">Pick unit...</option>
                                {(matchingAvail.length > 0 ? matchingAvail : availableDevices).map((d) => (
                                  <option key={d.id} value={d.id}>{d.equipment_code} ({d.category})</option>
                                ))}
                              </select>
                              <button type="button" className="eq-card-btn eq-card-btn--primary" disabled={busy || !chosenDeviceId} onClick={() => void handleAssignDevice(r)}>
                                Confirm
                              </button>
                            </div>
                          ) : (
                            <button type="button" className="eq-card-btn eq-card-btn--primary" onClick={() => { setAssigningReqId(r.id); setChosenDeviceId('') }}>
                              Assign
                            </button>
                          )
                        ) : null}
                        {(r.status === 'pending' || r.status === 'approved') ? (
                          <button type="button" className="eq-card-btn" disabled={busy} onClick={() => void handleReview(r, 'cancel')}>
                            Cancel
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
