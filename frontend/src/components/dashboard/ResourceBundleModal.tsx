import { useCallback, useEffect, useMemo, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CloseIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import { fetchEquipmentCategories } from '../../services/equipmentService.ts'
import {
  canAllocateBundles,
  cancelResourceBundle,
  confirmResourceBundle,
  fetchResourceBundleById,
  fetchResourceBundles,
  formatBundleStatusLabel,
  holdResourceBundle,
} from '../../services/resourceBundleService.ts'
import type {
  EncounterResponse,
  HospitalRole,
  ResourceBundleResponse,
} from '../../types/api.ts'

interface ResourceBundleModalProps {
  encounter: EncounterResponse | null
  userRole: HospitalRole
  onClose: () => void
  onChanged: () => void
}

const BED_CATEGORY_OPTIONS = [
  'Emergency',
  'Critical Care',
  'Cardiac',
  'Standard',
] as const

const DEFAULT_EQUIPMENT_CATEGORIES = [
  'Ventilators',
  'Patient Monitors',
  'Defibrillators',
  'Oxygen Cylinders',
  'Infusion Pumps',
  'Suction Machines',
  'ECG Machines',
  'Nebulizers',
  'Wheelchairs',
  'Stretchers',
] as const

const QUALIFIED_STAFF_ROLES: ReadonlyArray<{ value: HospitalRole; label: string }> = [
  { value: 'triage_nurse', label: 'Triage Nurse' },
  { value: 'physician', label: 'Physician / Attending' },
  { value: 'emergency_coordinator', label: 'Emergency Coordinator' },
  { value: 'ambulance_dispatcher', label: 'Ambulance Dispatcher' },
  { value: 'supply_manager', label: 'Supply Manager' },
]

function formatDateTime(iso: string | null): string {
  if (!iso) return '—'
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString([], {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatRemaining(expiresAtIso: string, nowMs: number): string {
  const diffSec = Math.floor((new Date(expiresAtIso).getTime() - nowMs) / 1000)
  if (diffSec <= 0) return 'Expired'
  const mins = Math.floor(diffSec / 60)
  const secs = diffSec % 60
  return `${mins}:${String(secs).padStart(2, '0')}`
}

export function ResourceBundleModal({
  encounter,
  userRole,
  onClose,
  onChanged,
}: ResourceBundleModalProps) {
  const isAuthorized = canAllocateBundles(userRole)

  const [existingBundles, setExistingBundles] = useState<ResourceBundleResponse[]>([])
  const [activeBundle, setActiveBundle] = useState<ResourceBundleResponse | null>(null)
  const [equipmentCatalog, setEquipmentCatalog] = useState<string[]>([
    ...DEFAULT_EQUIPMENT_CATEGORIES,
  ])

  const [requireBed, setRequireBed] = useState(true)
  const [bedCategory, setBedCategory] = useState(encounter?.required_bed_category ?? '')
  const [selectedEquipment, setSelectedEquipment] = useState<string[]>(() =>
    encounter?.required_equipment ? [encounter.required_equipment] : [],
  )
  const [staffRole, setStaffRole] = useState<HospitalRole | ''>('triage_nurse')
  const [holdMinutes, setHoldMinutes] = useState(10)
  const [notes, setNotes] = useState('')

  const [loading, setLoading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [conflictNotice, setConflictNotice] = useState<string | null>(null)
  const [successNotice, setSuccessNotice] = useState<string | null>(null)
  const [nowMs, setNowMs] = useState(() => Date.now())

  const loadContext = useCallback(
    async (encId: string, signal?: AbortSignal) => {
      try {
        const [bundles, cats] = await Promise.all([
          fetchResourceBundles({ encounter_id: encId }, signal),
          fetchEquipmentCategories(signal).catch(() => []),
        ])
        setError(null)
        setExistingBundles(bundles)
        const current =
          bundles.find((b) => b.status === 'held') ??
          bundles.find((b) => b.status === 'confirmed') ??
          bundles[0] ??
          null
        setActiveBundle(current)
        if (cats.length > 0) {
          setEquipmentCatalog(
            Array.from(new Set([...cats.map((c) => c.name), ...DEFAULT_EQUIPMENT_CATEGORIES])),
          )
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load existing resource bundle details.',
        )
      } finally {
        if (!signal?.aborted) setLoading(false)
      }
    },
    [],
  )

  useEffect(() => {
    if (!encounter) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      setLoading(true)
      void loadContext(encounter.id, controller.signal)
    }, 0)
    return () => {
      window.clearTimeout(timer)
      controller.abort()
    }
  }, [encounter, loadContext])

  useEffect(() => {
    if (!activeBundle || activeBundle.status !== 'held') return
    const timer = window.setInterval(() => setNowMs(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [activeBundle])

  useEffect(() => {
    if (!encounter) return
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKey)
    return () => document.removeEventListener('keydown', handleKey)
  }, [encounter, onClose])

  const hasActiveHoldOrConfirmed =
    activeBundle?.status === 'held' || activeBundle?.status === 'confirmed'

  const groupedItems = useMemo(() => {
    if (!activeBundle) {
      return { beds: [], equipment: [], staff: [] }
    }
    return {
      beds: activeBundle.items.filter((i) => i.resource_type === 'bed'),
      equipment: activeBundle.items.filter((i) => i.resource_type === 'equipment'),
      staff: activeBundle.items.filter((i) => i.resource_type === 'staff'),
    }
  }, [activeBundle])

  if (!encounter) return null

  const isClientExpired =
    activeBundle?.status === 'held' &&
    new Date(activeBundle.expires_at).getTime() <= nowMs

  const toggleEquipment = (cat: string) => {
    setSelectedEquipment((prev) =>
      prev.includes(cat) ? prev.filter((item) => item !== cat) : [...prev, cat],
    )
  }

  const handleHoldSubmit = async () => {
    if (!isAuthorized || busy) return
    if (!requireBed && selectedEquipment.length === 0 && !staffRole) {
      setError(
        'Select at least one resource requirement (bed, equipment, or qualified staff role).',
      )
      return
    }
    if (holdMinutes < 1 || holdMinutes > 60) {
      setError('Hold duration must be between 1 and 60 minutes.')
      return
    }

    setBusy(true)
    setError(null)
    setConflictNotice(null)
    setSuccessNotice(null)
    try {
      const created = await holdResourceBundle({
        encounter_id: encounter.id,
        require_bed: requireBed,
        bed_category: requireBed && bedCategory.trim() ? bedCategory.trim() : null,
        equipment_categories: selectedEquipment,
        staff_role: staffRole || null,
        hold_minutes: holdMinutes,
        notes: notes.trim() || null,
      })
      setActiveBundle(created)
      setExistingBundles((prev) => [created, ...prev.filter((b) => b.id !== created.id)])
      setNowMs(Date.now())
      setSuccessNotice(
        `Bundle ${created.bundle_code} held atomically. Confirm before expiry to finalize assignment.`,
      )
      onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflictNotice(
          `${err.message} No partial resources were reserved by this request.`,
        )
        void loadContext(encounter.id)
        onChanged()
      } else {
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to hold the requested resource bundle.',
        )
      }
    } finally {
      setBusy(false)
    }
  }

  const handleConfirm = async () => {
    if (!isAuthorized || !activeBundle || busy) return
    setBusy(true)
    setError(null)
    setConflictNotice(null)
    setSuccessNotice(null)
    try {
      const confirmed = await confirmResourceBundle(activeBundle.id)
      setActiveBundle(confirmed)
      setExistingBundles((prev) =>
        prev.map((b) => (b.id === confirmed.id ? confirmed : b)),
      )
      setSuccessNotice(
        `Bundle ${confirmed.bundle_code} confirmed. Bed is now Occupied and equipment is In Use.`,
      )
      onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflictNotice(err.message)
        try {
          const fresh = await fetchResourceBundleById(activeBundle.id)
          setActiveBundle(fresh)
          setExistingBundles((prev) =>
            prev.map((b) => (b.id === fresh.id ? fresh : b)),
          )
        } catch {
          void loadContext(encounter.id)
        }
        onChanged()
      } else {
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to confirm resource bundle.',
        )
      }
    } finally {
      setBusy(false)
    }
  }

  const handleCancel = async () => {
    if (!isAuthorized || !activeBundle || busy) return
    if (
      !window.confirm(
        `Cancel hold ${activeBundle.bundle_code}? All reserved bed, equipment, and staff holds will be released immediately.`,
      )
    ) {
      return
    }
    setBusy(true)
    setError(null)
    setConflictNotice(null)
    setSuccessNotice(null)
    try {
      const cancelled = await cancelResourceBundle(activeBundle.id)
      setActiveBundle(cancelled)
      setExistingBundles((prev) =>
        prev.map((b) => (b.id === cancelled.id ? cancelled : b)),
      )
      setSuccessNotice(
        `Bundle ${cancelled.bundle_code} cancelled. All reserved resources have been released.`,
      )
      onChanged()
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setConflictNotice(err.message)
        void loadContext(encounter.id)
        onChanged()
      } else {
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to cancel resource bundle.',
        )
      }
    } finally {
      setBusy(false)
    }
  }

  return (
    <div
      className="detail-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="bundle-modal-title"
      onClick={onClose}
    >
      <div className="detail-modal eq-modal-wide" onClick={(e) => e.stopPropagation()}>
        <header className="detail-modal-header">
          <div>
            <span className="search-type-badge search-type-badge--encounter">
              Resource Bundle
            </span>
            <h2 id="bundle-modal-title" className="detail-modal-title">
              Allocate Resource Bundle
            </h2>
            <p className="detail-modal-code">
              {encounter.patient_name} ({encounter.patient_code}) &middot;{' '}
              {encounter.encounter_code} &middot; {encounter.department}
            </p>
          </div>
          <button
            type="button"
            className="detail-modal-close"
            onClick={onClose}
            aria-label="Close resource bundle dialog"
          >
            <CloseIcon size={18} />
          </button>
        </header>

        <div className="detail-modal-body bundle-modal-body">
          {/* Patient & Encounter Summary */}
          <dl className="detail-grid bundle-summary-grid">
            <div>
              <dt>Patient</dt>
              <dd>{encounter.patient_name}</dd>
            </div>
            <div>
              <dt>Encounter ID</dt>
              <dd>{encounter.encounter_code}</dd>
            </div>
            <div>
              <dt>Department</dt>
              <dd>{encounter.department}</dd>
            </div>
            <div>
              <dt>Triage Priority</dt>
              <dd>
                <span className={`queue-priority queue-priority--${encounter.triage_priority}`}>
                  {encounter.triage_priority}
                </span>
              </dd>
            </div>
            <div>
              <dt>Encounter Status</dt>
              <dd>{encounter.status_label}</dd>
            </div>
            <div>
              <dt>Bed Allocation</dt>
              <dd>{encounter.bed_allocation_status_label}</dd>
            </div>
          </dl>

          {!isAuthorized ? (
            <AlertBanner
              variant="warning"
              title="Read-only access"
              message="Your role cannot create, confirm, or cancel resource bundle allocations. Contact an Administrator, Emergency Coordinator, Physician, or Triage Nurse."
            />
          ) : null}

          {error ? (
            <AlertBanner variant="error" title="Allocation failed" message={error} />
          ) : null}

          {conflictNotice ? (
            <AlertBanner
              variant="warning"
              title="Resource conflict (HTTP 409)"
              message={conflictNotice}
            />
          ) : null}

          {successNotice ? (
            <AlertBanner variant="notice" title="Bundle updated" message={successNotice} />
          ) : null}

          {loading ? (
            <p className="queue-empty">Loading resource bundle status&hellip;</p>
          ) : null}

          {/* Active / Most Recent Bundle View */}
          {activeBundle ? (
            <section className={`bundle-status-card bundle-status-card--${activeBundle.status}`}>
              <div className="bundle-status-head">
                <div>
                  <span className={`bundle-status-pill bundle-status-pill--${activeBundle.status}`}>
                    {formatBundleStatusLabel(activeBundle.status)}
                  </span>
                  <h3 className="bundle-code-title">{activeBundle.bundle_code}</h3>
                  <p className="bundle-meta-line">
                    Created: {formatDateTime(activeBundle.created_at)} &middot; Expires:{' '}
                    {formatDateTime(activeBundle.expires_at)}
                  </p>
                  {activeBundle.confirmed_at ? (
                    <p className="bundle-meta-line">
                      Confirmed: {formatDateTime(activeBundle.confirmed_at)}
                    </p>
                  ) : null}
                  {activeBundle.expired_at ? (
                    <p className="bundle-meta-line">
                      Expired: {formatDateTime(activeBundle.expired_at)}
                    </p>
                  ) : null}
                  {activeBundle.cancelled_at ? (
                    <p className="bundle-meta-line">
                      Cancelled: {formatDateTime(activeBundle.cancelled_at)}
                    </p>
                  ) : null}
                </div>

                {activeBundle.status === 'held' ? (
                  <span
                    className={`bed-hold-timer${isClientExpired ? ' bundle-timer--expired' : ''}`}
                  >
                    {isClientExpired
                      ? 'Expired — pending check'
                      : `Expires in ${formatRemaining(activeBundle.expires_at, nowMs)}`}
                  </span>
                ) : null}
              </div>

              {/* Matched Resources Returned by Backend */}
              <div className="bundle-items-grid">
                <div className="bundle-item-box">
                  <span className="bundle-item-type">Assigned Bed</span>
                  {groupedItems.beds.length > 0 ? (
                    groupedItems.beds.map((item) => (
                      <div key={item.id} className="bundle-item-detail">
                        <strong>{item.resource_code}</strong>
                        <span>{item.resource_label}</span>
                        <span className="bundle-item-state">
                          {item.is_active ? 'Reserved / Active' : 'Released'}
                        </span>
                      </div>
                    ))
                  ) : (
                    <span className="bundle-item-none">No bed requested</span>
                  )}
                </div>

                <div className="bundle-item-box">
                  <span className="bundle-item-type">Assigned Equipment</span>
                  {groupedItems.equipment.length > 0 ? (
                    groupedItems.equipment.map((item) => (
                      <div key={item.id} className="bundle-item-detail">
                        <strong>{item.resource_code}</strong>
                        <span>{item.resource_label}</span>
                        <span className="bundle-item-state">
                          {item.is_active ? 'Reserved / Active' : 'Released'}
                        </span>
                      </div>
                    ))
                  ) : (
                    <span className="bundle-item-none">No equipment requested</span>
                  )}
                </div>

                <div className="bundle-item-box">
                  <span className="bundle-item-type">Qualified Staff</span>
                  {groupedItems.staff.length > 0 ? (
                    groupedItems.staff.map((item) => (
                      <div key={item.id} className="bundle-item-detail">
                        <strong>{item.resource_code}</strong>
                        <span>{item.resource_label}</span>
                        <span className="bundle-item-state">
                          {item.is_active ? 'Reserved / Active' : 'Released'}
                        </span>
                      </div>
                    ))
                  ) : (
                    <span className="bundle-item-none">No staff role requested</span>
                  )}
                </div>
              </div>

              {activeBundle.notes ? (
                <p className="bundle-notes-line">
                  <strong>Notes:</strong> {activeBundle.notes}
                </p>
              ) : null}

              {activeBundle.status === 'held' && isAuthorized ? (
                <div className="bed-hold-actions" style={{ marginTop: '0.85rem' }}>
                  <button
                    type="button"
                    className="btn-primary bed-action-btn"
                    disabled={busy}
                    onClick={() => void handleConfirm()}
                  >
                    {busy ? 'Processing…' : 'Confirm Bundle'}
                  </button>
                  <button
                    type="button"
                    className="queue-refresh-btn"
                    disabled={busy}
                    onClick={() => void handleCancel()}
                  >
                    {busy ? 'Processing…' : 'Cancel Hold'}
                  </button>
                </div>
              ) : null}
            </section>
          ) : null}

          {/* New Hold Request Form (only when no active HELD/CONFIRMED bundle exists) */}
          {!hasActiveHoldOrConfirmed && isAuthorized ? (
            <section className="bundle-request-section" aria-labelledby="bundle-req-heading">
              <h3 id="bundle-req-heading" className="detail-docs-title">
                Request New Atomic Hold
              </h3>
              <p className="form-hint" style={{ marginTop: '0.15rem', marginBottom: '0.75rem' }}>
                The server matches and reserves the lowest eligible Bed, Equipment, and
                Qualified Staff IDs together inside one atomic transaction. If any required
                resource is unavailable, nothing is reserved.
              </p>

              <div className="intake-grid">
                <div className="form-field">
                  <label className="bundle-checkbox-row" htmlFor="bundle-req-bed">
                    <input
                      id="bundle-req-bed"
                      type="checkbox"
                      checked={requireBed}
                      disabled={busy}
                      onChange={(e) => setRequireBed(e.target.checked)}
                    />
                    <span>Require a hospital bed</span>
                  </label>
                  <select
                    aria-label="Required bed category"
                    className="form-select"
                    value={bedCategory}
                    disabled={busy || !requireBed}
                    onChange={(e) => setBedCategory(e.target.value)}
                  >
                    <option value="">Any compatible bed in department</option>
                    {BED_CATEGORY_OPTIONS.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-field">
                  <label htmlFor="bundle-staff-role" className="form-label">
                    Required Qualified Staff Role
                  </label>
                  <select
                    id="bundle-staff-role"
                    className="form-select"
                    value={staffRole}
                    disabled={busy}
                    onChange={(e) => setStaffRole(e.target.value as HospitalRole | '')}
                  >
                    <option value="">No specific staff role required</option>
                    {QUALIFIED_STAFF_ROLES.map((r) => (
                      <option key={r.value} value={r.value}>
                        {r.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="form-field intake-field--span2">
                  <span className="form-label">Required Equipment Categories</span>
                  <div className="bundle-eq-chips" role="group" aria-label="Equipment categories">
                    {equipmentCatalog.map((cat) => {
                      const active = selectedEquipment.includes(cat)
                      return (
                        <button
                          key={cat}
                          type="button"
                          className={`bundle-eq-chip${active ? ' bundle-eq-chip--active' : ''}`}
                          aria-pressed={active}
                          disabled={busy}
                          onClick={() => toggleEquipment(cat)}
                        >
                          {cat}
                        </button>
                      )
                    })}
                  </div>
                </div>

                <div className="form-field">
                  <label htmlFor="bundle-hold-minutes" className="form-label">
                    Hold Duration (Minutes)
                  </label>
                  <input
                    id="bundle-hold-minutes"
                    type="number"
                    min={1}
                    max={60}
                    className="form-input"
                    value={holdMinutes}
                    disabled={busy}
                    onChange={(e) =>
                      setHoldMinutes(Math.max(1, Math.min(60, Number(e.target.value) || 10)))
                    }
                  />
                </div>

                <div className="form-field">
                  <label htmlFor="bundle-notes" className="form-label">
                    Operational Notes (Optional)
                  </label>
                  <input
                    id="bundle-notes"
                    type="text"
                    maxLength={300}
                    className="form-input"
                    placeholder="e.g. Ventilator setup before arrival"
                    value={notes}
                    disabled={busy}
                    onChange={(e) => setNotes(e.target.value)}
                  />
                </div>
              </div>

              <div className="bed-hold-actions" style={{ marginTop: '0.9rem' }}>
                <button
                  type="button"
                  className="btn-primary bed-action-btn"
                  disabled={busy}
                  onClick={() => void handleHoldSubmit()}
                >
                  {busy ? 'Reserving Atomically…' : 'Request Atomic Bundle Hold'}
                </button>
              </div>
            </section>
          ) : null}

          {/* Previous Bundle History for this Encounter */}
          {existingBundles.length > 1 ? (
            <section className="detail-docs-section">
              <h3 className="detail-docs-title">Bundle History for Encounter</h3>
              <div className="queue-table-wrap" style={{ marginTop: '0.5rem' }}>
                <table className="queue-table">
                  <thead>
                    <tr>
                      <th>Bundle</th>
                      <th>Status</th>
                      <th>Resources</th>
                      <th>Created</th>
                    </tr>
                  </thead>
                  <tbody>
                    {existingBundles.map((b) => (
                      <tr
                        key={b.id}
                        className="clickable-table-row"
                        onClick={() => setActiveBundle(b)}
                      >
                        <td className="queue-id">{b.bundle_code}</td>
                        <td>
                          <span className={`bundle-status-pill bundle-status-pill--${b.status}`}>
                            {formatBundleStatusLabel(b.status)}
                          </span>
                        </td>
                        <td>{b.items.map((i) => i.resource_code).join(', ') || '—'}</td>
                        <td>{formatDateTime(b.created_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          ) : null}
        </div>

        <footer className="detail-modal-footer">
          <button
            type="button"
            className="queue-refresh-btn"
            disabled={busy}
            onClick={() => void loadContext(encounter.id)}
          >
            Refresh
          </button>
          <button type="button" className="queue-refresh-btn" onClick={onClose}>
            Close
          </button>
        </footer>
      </div>
    </div>
  )
}
