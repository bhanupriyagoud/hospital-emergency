import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CloseIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import {
  assignEquipmentDevice,
  fetchCategoryAvailability,
  returnDeviceWithCondition,
  submitEquipmentRequest,
} from '../../services/equipmentService.ts'
import type {
  CategoryAvailabilityResponse,
  EncounterResponse,
  EquipmentDeviceResponse,
  HospitalRole,
} from '../../types/api.ts'

interface EquipmentGalleryModalProps {
  categoryName: string
  imageUrl: string
  userRole: HospitalRole
  departments: readonly string[]
  encounters: readonly EncounterResponse[]
  onClose: () => void
  onDataChanged: (message: string) => void
}

type ModalTab = 'availability' | 'request'

function fmtDT(iso: string | null): string {
  if (!iso) return 'No updates yet'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], {
        day: 'numeric',
        month: 'short',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
}

export function EquipmentGalleryModal({
  categoryName,
  imageUrl,
  userRole,
  departments,
  encounters,
  onClose,
  onDataChanged,
}: EquipmentGalleryModalProps) {
  const canOperate =
    userRole === 'administrator' ||
    userRole === 'emergency_coordinator' ||
    userRole === 'physician' ||
    userRole === 'triage_nurse' ||
    userRole === 'supply_manager'

  const [tab, setTab] = useState<ModalTab>('availability')
  const [data, setData] = useState<CategoryAvailabilityResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  // Request form state
  const [reqQty, setReqQty] = useState('1')
  const [reqDept, setReqDept] = useState(departments[0] ?? 'Emergency Dept (ED)')
  const [reqPatientCode, setReqPatientCode] = useState('')
  const [reqPurpose, setReqPurpose] = useState('')

  // Quick Assign confirmation state
  const [assignTarget, setAssignTarget] = useState<EquipmentDeviceResponse | null>(null)
  const [assignEncId, setAssignEncId] = useState(encounters[0]?.id ?? '')
  const [assignNotes, setAssignNotes] = useState('')

  // Return with condition state
  const [returnTarget, setReturnTarget] = useState<EquipmentDeviceResponse | null>(null)
  const [condition, setCondition] = useState<'good' | 'needs_inspection' | 'damaged'>('good')
  const [damagedUnavailable, setDamagedUnavailable] = useState(false)
  const [returnNotes, setReturnNotes] = useState('')

  const refresh = useCallback((msg?: string) => {
    if (msg) setNotice(msg)
    setTick((t) => t + 1)
    if (msg) onDataChanged(msg)
  }, [onDataChanged])

  useEffect(() => {
    const controller = new AbortController()
    fetchCategoryAvailability(categoryName, controller.signal)
      .then((res) => {
        setData(res)
        setError(null)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to fetch real-time availability.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [categoryName, tick])

  const handleSubmitRequest = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    const qty = Number(reqQty)
    if (!Number.isInteger(qty) || qty < 1) {
      setError('Enter a valid quantity of at least 1.')
      return
    }
    if (data && data.available_quantity > 0 && qty > data.available_quantity) {
      setError(
        `Cannot request ${qty} unit(s): only ${data.available_quantity} currently available.`,
      )
      return
    }
    setBusy(true)
    setError(null)
    try {
      const created = await submitEquipmentRequest({
        category: categoryName,
        requested_quantity: qty,
        department: reqDept,
        patient_code: reqPatientCode.trim() || undefined,
        purpose: reqPurpose.trim(),
      })
      setReqQty('1')
      setReqPatientCode('')
      setReqPurpose('')
      setTab('availability')
      refresh(
        `Request ${created.request_code} submitted (${created.status_label}). Track it in My Equipment Requests.`,
      )
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to submit request.')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmAssign = async () => {
    if (!assignTarget || busy) return
    setBusy(true)
    setError(null)
    try {
      await assignEquipmentDevice(assignTarget.id, {
        target_type: assignEncId ? 'patient' : 'department',
        encounter_id: assignEncId || undefined,
        target_department: assignEncId ? undefined : assignTarget.department,
        notes: assignNotes.trim() || `Assigned via ${categoryName} gallery modal`,
      })
      const code = assignTarget.equipment_code
      setAssignTarget(null)
      setAssignNotes('')
      refresh(`Assigned ${code} — live availability updated immediately.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to assign equipment.')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmReturn = async () => {
    if (!returnTarget || busy) return
    setBusy(true)
    setError(null)
    try {
      const res = await returnDeviceWithCondition(returnTarget.id, {
        condition,
        mark_unavailable_if_damaged: damagedUnavailable,
        return_notes: returnNotes.trim() || undefined,
      })
      setReturnTarget(null)
      setReturnNotes('')
      refresh(`${res.device_code}: ${res.message}`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to return equipment.')
    } finally {
      setBusy(false)
    }
  }

  const availableDevices = (data?.devices ?? []).filter((d) => d.status === 'available')
  const inUseDevices = (data?.devices ?? []).filter((d) => d.status === 'in_use')

  return (
    <div className="detail-modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="gallery-modal-title">
      <div className="detail-modal eq-modal-wide eq-gallery-modal">
        <header className="detail-modal-header">
          <div>
            <h3 id="gallery-modal-title" className="detail-modal-title">{categoryName}</h3>
            <p className="detail-modal-code">
              Live availability &middot; Updated: {fmtDT(data?.last_updated_at ?? null)}
            </p>
          </div>
          <button type="button" className="detail-modal-close" onClick={onClose} aria-label="Close">
            <CloseIcon size={18} />
          </button>
        </header>

        <div className="detail-modal-body">
          {error ? <AlertBanner variant="error" title="Action failed" message={error} /> : null}
          {notice ? <AlertBanner variant="notice" title="Success" message={notice} /> : null}

          <div className="eq-gm-hero">
            <img
              src={imageUrl}
              alt={categoryName}
              className="eq-gm-hero-img"
            />
            <div className="eq-gm-hero-info">
              <p className="eq-gm-desc">
                {data?.usage_description ??
                  'Reusable hospital medical equipment tracked for emergency care operations.'}
              </p>
              <p className="eq-gm-cond">
                <strong>Condition:</strong> {data?.condition_summary ?? 'Checking...'}
              </p>
              <div className="eq-gm-stats">
                <div className="eq-gm-stat">
                  <span>{data?.total_quantity ?? 0}</span>
                  <small>Total</small>
                </div>
                <div className="eq-gm-stat eq-gm-stat--available">
                  <span>{data?.available_quantity ?? 0}</span>
                  <small>Available</small>
                </div>
                <div className="eq-gm-stat eq-gm-stat--reserved">
                  <span>{(data?.in_use_quantity ?? 0) + (data?.reserved_quantity ?? 0)}</span>
                  <small>In Use / Rsv</small>
                </div>
                <div className="eq-gm-stat eq-gm-stat--maintenance">
                  <span>{data?.under_maintenance_quantity ?? 0}</span>
                  <small>Maintenance</small>
                </div>
                <div className="eq-gm-stat eq-gm-stat--unavailable">
                  <span>{data?.unavailable_quantity ?? 0}</span>
                  <small>Unavailable</small>
                </div>
              </div>
            </div>
          </div>

          <div className="eq-section-tabs" role="tablist">
            <button
              type="button"
              role="tab"
              className={`eq-tab-btn${tab === 'availability' ? ' eq-tab-btn--active' : ''}`}
              onClick={() => setTab('availability')}
            >
              Availability &amp; Actions
            </button>
            <button
              type="button"
              role="tab"
              className={`eq-tab-btn${tab === 'request' ? ' eq-tab-btn--active' : ''}`}
              onClick={() => setTab('request')}
            >
              Request Equipment
            </button>
          </div>

          {loading ? (
            <p className="queue-empty">Loading equipment availability&hellip;</p>
          ) : null}

          {!loading && tab === 'availability' ? (
            <>
              {(data?.available_quantity ?? 0) === 0 ? (
                <AlertBanner
                  variant="warning"
                  title="Currently unavailable"
                  message="No units of this equipment are currently Available. You can still submit a Pending request under the Request Equipment tab."
                />
              ) : null}

              {data && data.department_summary.length > 0 ? (
                <div className="queue-table-wrap">
                  <table className="queue-table">
                    <thead>
                      <tr>
                        <th>Department</th>
                        <th>Total</th>
                        <th>Available</th>
                        <th>In Use</th>
                        <th>Reserved</th>
                        <th>Maint.</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.department_summary.map((row) => (
                        <tr key={row.department}>
                          <td>{row.department}</td>
                          <td>{row.total}</td>
                          <td><span className="eq-gm-dot eq-gm-dot--green">{row.available}</span></td>
                          <td>{row.in_use}</td>
                          <td><span className="eq-gm-dot eq-gm-dot--orange">{row.reserved}</span></td>
                          <td><span className="eq-gm-dot eq-gm-dot--grey">{row.under_maintenance}</span></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : null}

              {/* Quick Assign Confirmation */}
              {assignTarget ? (
                <div className="bed-decision-box">
                  <p className="bed-decision-prompt">
                    <strong>Confirm Assignment:</strong> {assignTarget.equipment_code} ({assignTarget.location})
                  </p>
                  <div className="intake-grid" style={{ marginBottom: '0.6rem' }}>
                    <select
                      className="form-select"
                      value={assignEncId}
                      onChange={(e) => setAssignEncId(e.target.value)}
                    >
                      <option value="">Assign to department ({assignTarget.department})</option>
                      {encounters.map((enc) => (
                        <option key={enc.id} value={enc.id}>
                          {enc.patient_name} ({enc.encounter_code})
                        </option>
                      ))}
                    </select>
                    <input
                      className="form-input"
                      placeholder="Assignment notes (optional)"
                      value={assignNotes}
                      onChange={(e) => setAssignNotes(e.target.value)}
                    />
                  </div>
                  <div className="eq-card-actions">
                    <button type="button" className="btn-primary bed-action-btn" disabled={busy} onClick={() => void handleConfirmAssign()}>
                      {busy ? 'Assigning...' : 'Confirm Take / Assign'}
                    </button>
                    <button type="button" className="queue-refresh-btn" onClick={() => setAssignTarget(null)}>Cancel</button>
                  </div>
                </div>
              ) : null}

              {/* Quick Condition Return */}
              {returnTarget ? (
                <div className="bed-decision-box">
                  <p className="bed-decision-prompt">
                    <strong>Return {returnTarget.equipment_code}</strong> &mdash; Check condition before updating status:
                  </p>
                  <div className="intake-grid" style={{ marginBottom: '0.6rem' }}>
                    <select
                      className="form-select"
                      value={condition}
                      onChange={(e) => setCondition(e.target.value as 'good' | 'needs_inspection' | 'damaged')}
                    >
                      <option value="good">Good Condition &mdash; Mark Available</option>
                      <option value="needs_inspection">Needs Cleaning / Inspection</option>
                      <option value="damaged">Damaged &mdash; Send to Maintenance / Unavailable</option>
                    </select>
                    <input
                      className="form-input"
                      placeholder="Return condition notes"
                      value={returnNotes}
                      onChange={(e) => setReturnNotes(e.target.value)}
                    />
                  </div>
                  {condition === 'damaged' ? (
                    <label style={{ display: 'flex', gap: '0.45rem', alignItems: 'center', fontSize: '0.82rem', marginBottom: '0.5rem' }}>
                      <input type="checkbox" checked={damagedUnavailable} onChange={(e) => setDamagedUnavailable(e.target.checked)} />
                      <span>Mark Out of Service (Unavailable) instead of Under Maintenance</span>
                    </label>
                  ) : null}
                  <div className="eq-card-actions">
                    <button type="button" className="btn-primary bed-action-btn" disabled={busy} onClick={() => void handleConfirmReturn()}>
                      {busy ? 'Returning...' : 'Confirm Return'}
                    </button>
                    <button type="button" className="queue-refresh-btn" onClick={() => setReturnTarget(null)}>Cancel</button>
                  </div>
                </div>
              ) : null}

              {canOperate && (availableDevices.length > 0 || inUseDevices.length > 0) ? (
                <div>
                  <h4 className="dash-panel-title" style={{ fontSize: '0.86rem', marginBottom: '0.45rem' }}>
                    Take / Assign or Return Live Units
                  </h4>
                  <div className="eq-card-actions">
                    {availableDevices.slice(0, 6).map((d) => (
                      <button
                        key={d.id}
                        type="button"
                        className="eq-card-btn eq-card-btn--primary"
                        onClick={() => { setReturnTarget(null); setAssignTarget(d) }}
                      >
                        Take {d.equipment_code} ({d.location})
                      </button>
                    ))}
                    {inUseDevices.slice(0, 6).map((d) => (
                      <button
                        key={d.id}
                        type="button"
                        className="eq-card-btn"
                        onClick={() => { setAssignTarget(null); setReturnTarget(d) }}
                      >
                        Return {d.equipment_code}
                      </button>
                    ))}
                  </div>
                </div>
              ) : null}
            </>
          ) : null}

          {!loading && tab === 'request' ? (
            <form className="intake-form" onSubmit={handleSubmitRequest}>
              {(data?.available_quantity ?? 0) === 0 ? (
                <AlertBanner
                  variant="warning"
                  title="Out of available stock"
                  message="No units are currently ready. Submitting creates a Pending request for Administrator review."
                />
              ) : (
                <p className="dash-panel-sub">
                  Up to <strong>{data?.available_quantity ?? 0}</strong> unit(s) currently available to request.
                </p>
              )}
              <div className="intake-grid">
                <div className="form-field">
                  <label className="form-label">Required Quantity *</label>
                  <input
                    className="form-input"
                    type="number"
                    min={1}
                    max={(data?.available_quantity ?? 0) > 0 ? data?.available_quantity : 20}
                    value={reqQty}
                    onChange={(e) => setReqQty(e.target.value)}
                    required
                  />
                </div>
                <div className="form-field">
                  <label className="form-label">Hospital Department *</label>
                  <select className="form-select" value={reqDept} onChange={(e) => setReqDept(e.target.value)} required>
                    {departments.map((d) => (
                      <option key={d} value={d}>{d}</option>
                    ))}
                  </select>
                </div>
                <div className="form-field">
                  <label className="form-label">Patient ID / Case ID (Optional)</label>
                  <input
                    className="form-input"
                    placeholder="e.g. PAT-20261222-XXXX or ENC-..."
                    value={reqPatientCode}
                    onChange={(e) => setReqPatientCode(e.target.value)}
                  />
                </div>
                <div className="form-field">
                  <label className="form-label">Purpose / Reason *</label>
                  <input
                    className="form-input"
                    placeholder="e.g. Stabilization in Trauma Bay 1"
                    value={reqPurpose}
                    onChange={(e) => setReqPurpose(e.target.value)}
                    required
                  />
                </div>
              </div>
              <div className="eq-card-actions">
                <button type="submit" className="btn-primary bed-action-btn" disabled={busy}>
                  {busy ? 'Submitting...' : 'Submit Equipment Request'}
                </button>
              </div>
            </form>
          ) : null}
        </div>

        <div className="detail-modal-footer">
          <button type="button" className="queue-refresh-btn" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}
