import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { ApiError } from '../../services/api.ts'
import {
  createTransferRequest,
  updateTransferRequest,
} from '../../services/adminService.ts'
import { fetchDepartments } from '../../services/bedService.ts'
import { fetchEncounters } from '../../services/patientService.ts'
import {
  canExecuteAtomicTransfer,
  executeAtomicTransfer,
  fetchTransferHistory,
} from '../../services/transferService.ts'
import type {
  DepartmentOccupancyDetailResponse,
  EncounterResponse,
  HospitalRole,
  PriorityLevel,
  TransferDirection,
  TransferRecordResponse,
  TransferResponse,
  TransferStatus,
} from '../../types/api.ts'

interface TransfersPanelProps {
  transfers: readonly TransferResponse[]
  userRole?: HospitalRole
  onChanged?: () => void
}

const CAN_MANAGE_TRANSFERS = new Set<HospitalRole>([
  'administrator',
  'emergency_coordinator',
  'ambulance_dispatcher',
])

const EQ_CATEGORY_OPTIONS = [
  'Ventilators',
  'Patient Monitors',
  'Defibrillators',
  'Oxygen Cylinders',
  'Infusion Pumps',
] as const

const STAFF_ROLE_OPTIONS: ReadonlyArray<{ value: HospitalRole; label: string }> = [
  { value: 'triage_nurse', label: 'Triage Nurse' },
  { value: 'physician', label: 'Physician / Attending' },
  { value: 'emergency_coordinator', label: 'Emergency Coordinator' },
]

function fmtDT(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], {
        day: 'numeric',
        month: 'short',
        hour: '2-digit',
        minute: '2-digit',
      })
}

export function TransfersPanel({
  transfers,
  userRole,
  onChanged,
}: TransfersPanelProps) {
  const canManage = userRole !== undefined && CAN_MANAGE_TRANSFERS.has(userRole)
  const canAtomic = canExecuteAtomicTransfer(userRole)

  // Atomic transfer state
  const [encounters, setEncounters] = useState<EncounterResponse[]>([])
  const [departments, setDepartments] = useState<DepartmentOccupancyDetailResponse[]>([])
  const [history, setHistory] = useState<TransferRecordResponse[]>([])
  const [historyFilter, setHistoryFilter] = useState<'ALL' | TransferStatus>('ALL')
  const [selectedEncId, setSelectedEncId] = useState('')
  const [destDept, setDestDept] = useState('')
  const [destBedCat, setDestBedCat] = useState('')
  const [destEqCats, setDestEqCats] = useState<string[]>([])
  const [destStaffRole, setDestStaffRole] = useState<HospitalRole | ''>('')
  const [transferReason, setTransferReason] = useState('')
  const [atomicBusy, setAtomicBusy] = useState(false)
  const [atomicError, setAtomicError] = useState<string | null>(null)
  const [atomicResult, setAtomicResult] = useState<TransferRecordResponse | null>(null)
  const [histTick, setHistTick] = useState(0)

  // Legacy manual transfer request state
  const [direction, setDirection] = useState<TransferDirection>('outgoing')
  const [fromUnit, setFromUnit] = useState('')
  const [toUnit, setToUnit] = useState('')
  const [priority, setPriority] = useState<PriorityLevel>('P2')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    Promise.all([
      fetchEncounters({ activeOnly: true }, controller.signal).catch(() => []),
      fetchDepartments(controller.signal).catch(() => []),
      fetchTransferHistory({}, controller.signal).catch(() => []),
    ]).then(([encs, depts, hist]) => {
      setEncounters(Array.isArray(encs) ? encs : [])
      setDepartments(Array.isArray(depts) ? depts : [])
      setHistory(Array.isArray(hist) ? hist : [])
    })
    return () => controller.abort()
  }, [histTick, transfers.length])

  const selectedEncounter = encounters.find((e) => e.id === selectedEncId) ?? null
  const filteredHistory =
    historyFilter === 'ALL'
      ? history
      : history.filter((h) => h.status === historyFilter)

  const toggleEqCat = (cat: string) => {
    setDestEqCats((prev) =>
      prev.includes(cat) ? prev.filter((c) => c !== cat) : [...prev, cat],
    )
  }

  const handleAtomicTransfer = async (e: FormEvent) => {
    e.preventDefault()
    if (!canAtomic || atomicBusy) return
    if (!selectedEncId) {
      setAtomicError('Please select a patient encounter to transfer.')
      return
    }
    if (!destDept.trim()) {
      setAtomicError('Please select a destination department.')
      return
    }
    if (transferReason.trim().length < 5) {
      setAtomicError('Enter a meaningful transfer reason (at least 5 characters).')
      return
    }

    setAtomicBusy(true)
    setAtomicError(null)
    setAtomicResult(null)
    try {
      const result = await executeAtomicTransfer({
        encounter_id: selectedEncId,
        destination_department: destDept.trim(),
        reason: transferReason.trim(),
        require_bed: true,
        destination_bed_category: destBedCat.trim() || null,
        destination_equipment_categories: destEqCats.length > 0 ? destEqCats : null,
        destination_staff_role: destStaffRole || null,
      })
      setAtomicResult(result)
      setTransferReason('')
      setDestEqCats([])
      setHistTick((t) => t + 1)
      onChanged?.()
    } catch (err) {
      setAtomicError(
        err instanceof ApiError
          ? err.message
          : 'Transfer failed. Existing source assignment was preserved.',
      )
      setHistTick((t) => t + 1)
      onChanged?.()
    } finally {
      setAtomicBusy(false)
    }
  }

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    if (!fromUnit.trim() || !toUnit.trim() || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const created = await createTransferRequest({
        direction,
        from_unit: fromUnit.trim(),
        to_unit: toUnit.trim(),
        priority,
        notes: notes.trim() || undefined,
      })
      setFromUnit('')
      setToUnit('')
      setNotes('')
      setNotice(`Created transfer request ${created.transfer_code}.`)
      onChanged?.()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not create transfer request.')
    } finally {
      setBusy(false)
    }
  }

  const handleStatusChange = async (tr: TransferResponse, status: TransferStatus) => {
    if (status === tr.status) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await updateTransferRequest(tr.id, { status })
      setNotice(`Updated transfer ${tr.transfer_code} to ${status.replace('_', ' ')}.`)
      onChanged?.()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update transfer.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="dash-module-view">
      {/* 1. Atomic Inter-Department Transfer */}
      <section className="dash-panel" aria-labelledby="atomic-transfer-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="atomic-transfer-title" className="dash-panel-title">
              Atomic Inter-Department Transfer
            </h2>
            <p className="dash-panel-sub">
              All-or-nothing destination resource allocation. If any required destination
              resource is unavailable, the source assignment is preserved unchanged.
            </p>
          </div>
        </header>

        {atomicError ? (
          <div style={{ marginBottom: '0.75rem' }}>
            <AlertBanner
              variant="warning"
              title="Transfer Rejected — Source Assignment Preserved"
              message={atomicError}
            />
          </div>
        ) : null}

        {atomicResult ? (
          <div style={{ marginBottom: '0.75rem' }}>
            <AlertBanner
              variant="notice"
              title={`Transfer Completed (${atomicResult.transfer_code})`}
              message={`Moved ${atomicResult.encounter_code ?? 'patient'} from ${atomicResult.from_unit} to ${atomicResult.to_unit}. Assigned: ${atomicResult.assigned_resources.join(', ') || '—'}. Released: ${atomicResult.released_resources.join(', ') || '—'}.`}
            />
          </div>
        ) : null}

        {canAtomic ? (
          <form onSubmit={handleAtomicTransfer} className="intake-grid" style={{ gap: '0.75rem' }}>
            <div className="form-field">
              <label htmlFor="tr-enc-select" className="form-label">
                Patient Encounter (Source)
              </label>
              <select
                id="tr-enc-select"
                className="form-select"
                value={selectedEncId}
                disabled={atomicBusy}
                onChange={(e) => setSelectedEncId(e.target.value)}
                required
              >
                <option value="">Select active encounter…</option>
                {encounters.map((enc) => (
                  <option key={enc.id} value={enc.id}>
                    {enc.encounter_code} — {enc.patient_name} ({enc.department}
                    {enc.assigned_bed_code ? ` · ${enc.assigned_bed_code}` : ''})
                  </option>
                ))}
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="tr-dest-dept" className="form-label">
                Destination Department
              </label>
              <select
                id="tr-dest-dept"
                className="form-select"
                value={destDept}
                disabled={atomicBusy}
                onChange={(e) => setDestDept(e.target.value)}
                required
              >
                <option value="">Select destination…</option>
                {departments
                  .filter(
                    (d) =>
                      !selectedEncounter ||
                      d.name.toLowerCase() !== selectedEncounter.department.toLowerCase(),
                  )
                  .map((d) => (
                    <option key={d.id} value={d.name}>
                      {d.name} ({d.available_beds} beds avail.)
                    </option>
                  ))}
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="tr-dest-bed-cat" className="form-label">
                Destination Bed Category (Optional)
              </label>
              <select
                id="tr-dest-bed-cat"
                className="form-select"
                value={destBedCat}
                disabled={atomicBusy}
                onChange={(e) => setDestBedCat(e.target.value)}
              >
                <option value="">Inherit / Any compatible bed</option>
                <option value="Emergency">Emergency</option>
                <option value="Critical Care">Critical Care</option>
                <option value="Cardiac">Cardiac</option>
                <option value="Standard">Standard</option>
              </select>
            </div>

            <div className="form-field">
              <label htmlFor="tr-dest-staff" className="form-label">
                Destination Qualified Staff (Optional)
              </label>
              <select
                id="tr-dest-staff"
                className="form-select"
                value={destStaffRole}
                disabled={atomicBusy}
                onChange={(e) => setDestStaffRole(e.target.value as HospitalRole | '')}
              >
                <option value="">Inherit from source bundle / None</option>
                {STAFF_ROLE_OPTIONS.map((r) => (
                  <option key={r.value} value={r.value}>
                    {r.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="form-field intake-field--span2">
              <span className="form-label">Destination Equipment (Optional — leave unselected to inherit source bundle)</span>
              <div className="bundle-eq-chips">
                {EQ_CATEGORY_OPTIONS.map((cat) => {
                  const active = destEqCats.includes(cat)
                  return (
                    <button
                      key={cat}
                      type="button"
                      className={`bundle-eq-chip${active ? ' bundle-eq-chip--active' : ''}`}
                      aria-pressed={active}
                      disabled={atomicBusy}
                      onClick={() => toggleEqCat(cat)}
                    >
                      {cat}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="form-field intake-field--span2">
              <label htmlFor="tr-reason" className="form-label">
                Transfer Reason (Required, min 5 characters)
              </label>
              <div style={{ display: 'flex', gap: '0.6rem', flexWrap: 'wrap' }}>
                <input
                  id="tr-reason"
                  className="form-input"
                  style={{ flex: 1, minWidth: 240 }}
                  placeholder="e.g. Escalation to ICU ventilator care"
                  value={transferReason}
                  disabled={atomicBusy}
                  onChange={(e) => setTransferReason(e.target.value)}
                  required
                />
                <button
                  type="submit"
                  className="btn-primary bed-action-btn"
                  disabled={atomicBusy}
                >
                  {atomicBusy ? 'Executing Transfer…' : 'Execute Atomic Transfer'}
                </button>
              </div>
            </div>
          </form>
        ) : (
          <p className="form-hint">
            Read-only view. Executing atomic transfers requires Administrator, Emergency
            Coordinator, Physician, or Triage Nurse permissions.
          </p>
        )}
      </section>

      {/* 2. Transfer Audit & Outcome History (COMPLETED / FAILED) */}
      <section className="dash-panel" aria-labelledby="transfer-history-title">
        <header className="dash-panel-header dash-panel-header--wrap">
          <div>
            <h2 id="transfer-history-title" className="dash-panel-title">
              Transfer Execution History
            </h2>
            <p className="dash-panel-sub">
              Completed and failed transfer attempts with assigned, released, and failure details
            </p>
          </div>
          <select
            aria-label="Filter transfer history by status"
            className="queue-dept-select"
            value={historyFilter}
            onChange={(e) => setHistoryFilter(e.target.value as 'ALL' | TransferStatus)}
          >
            <option value="ALL">All Statuses</option>
            <option value="completed">Completed</option>
            <option value="failed">Failed</option>
            <option value="pending">Pending</option>
            <option value="in_transit">In Transit</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </header>

        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Transfer ID</th>
                <th>Status</th>
                <th>Encounter</th>
                <th>From → To</th>
                <th>Assigned / Released</th>
                <th>Reason / Failure</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {filteredHistory.length > 0 ? (
                filteredHistory.map((tr) => (
                  <tr key={tr.id}>
                    <td className="queue-id">{tr.transfer_code}</td>
                    <td>
                      <span
                        className={`bundle-status-pill bundle-status-pill--${
                          tr.status === 'completed'
                            ? 'confirmed'
                            : tr.status === 'failed'
                              ? 'expired'
                              : tr.status === 'pending' || tr.status === 'in_transit'
                                ? 'held'
                                : 'cancelled'
                        }`}
                      >
                        {tr.status.replace('_', ' ').toUpperCase()}
                      </span>
                    </td>
                    <td>{tr.encounter_code ?? '—'}</td>
                    <td>
                      <span>{tr.from_unit}{tr.source_bed_code ? ` (${tr.source_bed_code})` : ''}</span>
                      <span className="queue-patient-sub">
                        → {tr.to_unit}{tr.destination_bed_code ? ` (${tr.destination_bed_code})` : ''}
                      </span>
                    </td>
                    <td>
                      <span className="queue-patient-name">
                        {tr.assigned_resources.length > 0
                          ? `In: ${tr.assigned_resources.join(', ')}`
                          : '—'}
                      </span>
                      {tr.released_resources.length > 0 ? (
                        <span className="queue-patient-sub">
                          Out: {tr.released_resources.join(', ')}
                        </span>
                      ) : null}
                    </td>
                    <td>
                      <span>{tr.reason ?? tr.notes ?? '—'}</span>
                      {tr.failure_reason ? (
                        <span className="queue-patient-sub" style={{ color: '#991b1b' }}>
                          {tr.failure_reason}
                        </span>
                      ) : null}
                    </td>
                    <td>{fmtDT(tr.completed_at ?? tr.failed_at ?? tr.requested_at)}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="queue-empty">
                    No transfer records found for this filter.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. General Dispatch Requests (preserved existing module) */}
      <section className="dash-panel" aria-labelledby="panel-transfers-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="panel-transfers-title" className="dash-panel-title">
              Inter-Facility &amp; Dispatch Transfer Queue
            </h2>
            <p className="dash-panel-sub">
              Incoming and outgoing transport dispatch requests
            </p>
          </div>
        </header>

        {error ? <AlertBanner variant="error" title="Transfer error" message={error} /> : null}
        {notice ? <AlertBanner variant="notice" title="Updated" message={notice} /> : null}

        {canManage ? (
          <form className="bed-register-grid" onSubmit={handleCreate} style={{ marginBottom: '1rem' }}>
            <select
              className="form-select"
              value={direction}
              onChange={(e) => setDirection(e.target.value as TransferDirection)}
            >
              <option value="outgoing">Outgoing</option>
              <option value="incoming">Incoming</option>
            </select>
            <input
              className="form-input"
              placeholder="From unit / hospital"
              value={fromUnit}
              onChange={(e) => setFromUnit(e.target.value)}
              required
            />
            <input
              className="form-input"
              placeholder="To unit / hospital"
              value={toUnit}
              onChange={(e) => setToUnit(e.target.value)}
              required
            />
            <select
              className="form-select"
              value={priority}
              onChange={(e) => setPriority(e.target.value as PriorityLevel)}
            >
              <option value="P1">P1 — Immediate</option>
              <option value="P2">P2 — Emergent</option>
              <option value="P3">P3 — Urgent</option>
              <option value="P4">P4 — Less Urgent</option>
            </select>
            <input
              className="form-input"
              placeholder="Notes (optional)"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
            />
            <button type="submit" className="btn-primary bed-add-btn" disabled={busy}>
              + Create Transfer
            </button>
          </form>
        ) : null}

        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Transfer ID</th>
                <th>Priority</th>
                <th>Direction</th>
                <th>From</th>
                <th>To</th>
                <th>Dispatcher</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {transfers.length > 0 ? (
                transfers.map((tr) => (
                  <tr key={tr.id}>
                    <td className="queue-id">{tr.transfer_code}</td>
                    <td>
                      <span className={`queue-priority queue-priority--${tr.priority}`}>
                        {tr.priority}
                      </span>
                    </td>
                    <td style={{ textTransform: 'capitalize' }}>{tr.direction}</td>
                    <td>{tr.from_unit}</td>
                    <td>{tr.to_unit}</td>
                    <td>{tr.assigned_dispatcher_name ?? 'Unassigned'}</td>
                    <td>
                      {canManage ? (
                        <select
                          className="form-select"
                          aria-label={`Status for ${tr.transfer_code}`}
                          value={tr.status}
                          disabled={busy}
                          onChange={(e) =>
                            void handleStatusChange(tr, e.target.value as TransferStatus)
                          }
                          style={{ minWidth: 120, height: 30, fontSize: '0.78rem' }}
                        >
                          <option value="pending">Pending</option>
                          <option value="in_transit">In Transit</option>
                          <option value="completed">Completed</option>
                          <option value="failed">Failed</option>
                          <option value="cancelled">Cancelled</option>
                        </select>
                      ) : (
                        <span className="queue-status" style={{ textTransform: 'capitalize' }}>
                          {tr.status.replace('_', ' ')}
                        </span>
                      )}
                    </td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="queue-empty">
                    No transfer requests found in the database.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  )
}
