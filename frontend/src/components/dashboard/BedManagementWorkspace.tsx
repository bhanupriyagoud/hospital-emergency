import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CloseIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import {
  cancelWaitingEntry,
  createBed,
  createDepartment,
  deleteBed,
  dischargeEncounter,
  fetchAllocationHistory,
  fetchBedInventory,
  fetchBedSummary,
  fetchDepartments,
  fetchWaitingList,
  releaseBed,
  supervisorOverrideBed,
  transferEncounterBed,
  updateBedStatus,
} from '../../services/bedService.ts'
import { fetchEncounterById } from '../../services/patientService.ts'
import {
  buildActiveResourceMaps,
  canAllocateBundles,
  fetchResourceBundles,
  formatBundleStatusLabel,
} from '../../services/resourceBundleService.ts'
import type {
  BedAllocationHistoryResponse,
  BedItemResponse,
  BedStatus,
  BedSummaryResponse,
  DepartmentOccupancyDetailResponse,
  EncounterResponse,
  HospitalRole,
  ResourceBundleResponse,
  WaitingListEntryResponse,
} from '../../types/api.ts'
import { ResourceBundlesPanel } from './ResourceBundlesPanel.tsx'

interface BedManagementWorkspaceProps {
  userRole: HospitalRole
  refreshToken: number
  onDataChanged: () => void
  onManageBed: (encounter: EncounterResponse) => void
  onAllocateBundle?: (encounter: EncounterResponse) => void
}

const BED_STATUS_LABELS: Record<BedStatus, string> = {
  available: 'Available',
  occupied: 'Occupied',
  held: 'HELD (Reserved)',
  maintenance: 'Under Maintenance',
}

const FALLBACK_DEPARTMENTS = [
  'Emergency Department (ED)',
  'Intensive Care Unit (ICU)',
  'General Ward',
  'Cardiac Care Unit (CCU)',
] as const

function fmtDateTime(iso: string | null): string {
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

export function BedManagementWorkspace({
  userRole,
  refreshToken,
  onDataChanged,
  onManageBed,
  onAllocateBundle,
}: BedManagementWorkspaceProps) {
  const isAdmin =
    userRole === 'administrator' || userRole === 'emergency_coordinator'
  const canAllocate = canAllocateBundles(userRole)

  const [summary, setSummary] = useState<BedSummaryResponse | null>(null)
  const [departments, setDepartments] = useState<
    DepartmentOccupancyDetailResponse[]
  >([])
  const [beds, setBeds] = useState<BedItemResponse[]>([])
  const [waitingList, setWaitingList] = useState<WaitingListEntryResponse[]>([])
  const [history, setHistory] = useState<BedAllocationHistoryResponse[]>([])
  const [bundles, setBundles] = useState<ResourceBundleResponse[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  // Filters
  const [deptFilter, setDeptFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState<'ALL' | BedStatus>('ALL')
  const [searchTerm, setSearchTerm] = useState('')

  // Add department form
  const [deptCode, setDeptCode] = useState('')
  const [deptName, setDeptName] = useState('')

  // Add bed form
  const [bedCode, setBedCode] = useState('')
  const [bedDept, setBedDept] = useState('')
  const [bedCategory, setBedCategory] = useState('Emergency')
  const [bedType, setBedType] = useState('Standard')
  const [floorWard, setFloorWard] = useState('Ground Floor')

  // Discharge, transfer & supervisor override modals
  const isSupervisor = userRole === 'administrator'
  const [dischargeTarget, setDischargeTarget] = useState<BedItemResponse | null>(null)
  const [cleaningChecked, setCleaningChecked] = useState(false)
  const [transferTarget, setTransferTarget] = useState<BedItemResponse | null>(null)
  const [destBedId, setDestBedId] = useState('')
  const [overrideTarget, setOverrideTarget] = useState<BedItemResponse | null>(null)
  const [overrideAction, setOverrideAction] = useState<'set_available' | 'set_maintenance'>('set_maintenance')
  const [overrideReason, setOverrideReason] = useState('')

  const reload = useCallback(() => {
    setTick((t) => t + 1)
    onDataChanged()
  }, [onDataChanged])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller

    const loadAll = async () => {
      setError(null)
      const [sumRes, deptRes, bedRes, waitRes, histRes, bundleRes] = await Promise.all([
        fetchBedSummary(signal),
        fetchDepartments(signal),
        fetchBedInventory({}, signal),
        fetchWaitingList(signal),
        fetchAllocationHistory(signal),
        fetchResourceBundles({}, signal).catch(() => []),
      ])
      setSummary(sumRes)
      setDepartments(deptRes)
      setBeds(bedRes)
      setWaitingList(waitRes)
      setHistory(histRes)
      setBundles(Array.isArray(bundleRes) ? bundleRes : [])
    }

    loadAll()
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load bed management data.',
        )
      })
      .finally(() => {
        if (!signal.aborted) setLoading(false)
      })

    return () => controller.abort()
  }, [tick, refreshToken])

  const bundleMaps = useMemo(() => buildActiveResourceMaps(bundles), [bundles])

  const deptNames = useMemo(() => {
    const fromDb = departments.map((d) => d.name)
    return fromDb.length > 0 ? fromDb : [...FALLBACK_DEPARTMENTS]
  }, [departments])

  const filteredBeds = useMemo(() => {
    const q = searchTerm.trim().toLowerCase()
    return beds.filter((b) => {
      if (deptFilter !== 'ALL' && b.department !== deptFilter) return false
      if (statusFilter !== 'ALL' && b.status !== statusFilter) return false
      if (!q) return true
      return (
        b.bed_code.toLowerCase().includes(q) ||
        b.department.toLowerCase().includes(q) ||
        b.bed_type.toLowerCase().includes(q) ||
        b.bed_category.toLowerCase().includes(q) ||
        (b.current_patient_name ?? '').toLowerCase().includes(q) ||
        (b.current_patient_code ?? '').toLowerCase().includes(q)
      )
    })
  }, [beds, deptFilter, statusFilter, searchTerm])

  const availableTransferBeds = useMemo(() => {
    if (!transferTarget) return []
    return beds.filter(
      (b) => b.status === 'available' && b.id !== transferTarget.id,
    )
  }, [beds, transferTarget])

  const handleAddDepartment = async (e: FormEvent) => {
    e.preventDefault()
    if (!deptCode.trim() || !deptName.trim() || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const created = await createDepartment({
        code: deptCode.trim(),
        name: deptName.trim(),
      })
      setNotice(`Added department ${created.name} (${created.code}).`)
      setDeptCode('')
      setDeptName('')
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not add department.')
    } finally {
      setBusy(false)
    }
  }

  const handleAddBed = async (e: FormEvent) => {
    e.preventDefault()
    const targetDept = bedDept || deptNames[0]
    if (!bedCode.trim() || !targetDept || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const created = await createBed({
        bed_code: bedCode.trim(),
        department: targetDept,
        bed_category: bedCategory.trim() || 'Standard',
        bed_type: bedType.trim() || 'Standard',
        floor_or_ward: floorWard.trim() || 'Ground Floor',
      })
      setNotice(`Registered bed ${created.bed_code} in ${created.department}.`)
      setBedCode('')
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not register bed.')
    } finally {
      setBusy(false)
    }
  }

  const handleToggleMaintenance = async (bed: BedItemResponse) => {
    if (busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    const nextStatus = bed.status === 'maintenance' ? 'available' : 'maintenance'
    try {
      await updateBedStatus(bed.id, nextStatus)
      setNotice(`Bed ${bed.bed_code} marked as ${BED_STATUS_LABELS[nextStatus]}.`)
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update bed status.')
    } finally {
      setBusy(false)
    }
  }

  const handleRemoveBed = async (bed: BedItemResponse) => {
    if (busy) return
    if (!window.confirm(`Remove bed ${bed.bed_code}? Occupied or reserved beds cannot be removed.`)) {
      return
    }
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await deleteBed(bed.id)
      setNotice(`Removed bed ${bed.bed_code}.`)
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not remove bed.')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmOverride = async () => {
    if (!overrideTarget || busy) return
    if (overrideReason.trim().length < 5) {
      setError('Supervisor override requires a reason of at least 5 characters.')
      return
    }
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await supervisorOverrideBed(
        overrideTarget.id,
        overrideAction,
        overrideReason.trim(),
      )
      setNotice(res.message)
      setOverrideTarget(null)
      setOverrideReason('')
      reload()
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : 'Supervisor override rejected.',
      )
    } finally {
      setBusy(false)
    }
  }

  const handleReleaseHold = async (bed: BedItemResponse) => {
    if (busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await releaseBed(bed.id)
      setNotice(`Released bed ${bed.bed_code}. Bed is now Available.`)
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not release bed.')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmDischarge = async () => {
    if (!dischargeTarget?.current_encounter_id || !cleaningChecked || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await dischargeEncounter(
        dischargeTarget.current_encounter_id,
        true,
      )
      setNotice(res.message)
      setDischargeTarget(null)
      setCleaningChecked(false)
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Discharge failed.')
    } finally {
      setBusy(false)
    }
  }

  const handleConfirmTransfer = async () => {
    if (!transferTarget?.current_encounter_id || !destBedId || busy) return
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const res = await transferEncounterBed(
        transferTarget.current_encounter_id,
        destBedId,
      )
      setNotice(res.message)
      setTransferTarget(null)
      setDestBedId('')
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Transfer failed.')
    } finally {
      setBusy(false)
    }
  }

  const handleAssignFromWaiting = async (entry: WaitingListEntryResponse) => {
    try {
      const enc = await fetchEncounterById(entry.encounter_id)
      onManageBed(enc)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load patient encounter.')
    }
  }

  const handleOpenBundleFromWaiting = async (entry: WaitingListEntryResponse) => {
    if (!onAllocateBundle) return
    try {
      const enc = await fetchEncounterById(entry.encounter_id)
      onAllocateBundle(enc)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not load patient encounter.')
    }
  }

  const handleCancelWaiting = async (entryId: string) => {
    setBusy(true)
    setError(null)
    try {
      await cancelWaitingEntry(entryId)
      setNotice('Waiting list entry cancelled.')
      reload()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not cancel entry.')
    } finally {
      setBusy(false)
    }
  }

  const activeAlerts = waitingList.filter((w) => w.status === 'bed_available')

  return (
    <div className="dash-module-view">
      {error ? (
        <AlertBanner variant="error" title="Bed Management error" message={error} />
      ) : null}

      {notice ? (
        <AlertBanner variant="notice" title="Updated" message={notice} />
      ) : null}

      {activeAlerts.length > 0 ? (
        <AlertBanner
          variant="warning"
          title="Compatible bed now available for waiting patients"
          message={`${activeAlerts.length} patient(s) on the waiting list have a newly available compatible bed. Review Section 4 (Patient Waiting List) to confirm allocation.`}
        />
      ) : null}

      {/* 1. Bed Availability Overview */}
      <section className="dash-bed-summary-strip" aria-label="Bed availability overview">
        <article className="bed-stat-card bed-stat-card--none">
          <span className="bed-stat-label">Total Beds</span>
          <strong className="bed-stat-value">{summary?.total_beds ?? 0}</strong>
        </article>
        <article className="bed-stat-card bed-stat-card--available">
          <span className="bed-stat-label">Available Beds</span>
          <strong className="bed-stat-value">{summary?.available_beds ?? 0}</strong>
        </article>
        <article className="bed-stat-card bed-stat-card--occupied">
          <span className="bed-stat-label">Occupied Beds</span>
          <strong className="bed-stat-value">{summary?.occupied_beds ?? 0}</strong>
        </article>
        <article className="bed-stat-card bed-stat-card--held">
          <span className="bed-stat-label">Reserved Beds</span>
          <strong className="bed-stat-value">{summary?.reserved_beds ?? 0}</strong>
        </article>
        <article className="bed-stat-card bed-stat-card--awaiting">
          <span className="bed-stat-label">Under Maintenance</span>
          <strong className="bed-stat-value">{summary?.maintenance_beds ?? 0}</strong>
        </article>
      </section>

      {/* 2. Physical Bed Inventory & Visual Layout */}
      <section className="dash-panel" aria-labelledby="bed-visual-title">
        <header className="dash-panel-header dash-panel-header--wrap">
          <div>
            <h2 id="bed-visual-title" className="dash-panel-title">
              2. Physical Bed Inventory
            </h2>
            <p className="dash-panel-sub">
              Live bed cards color-coded by status &middot; Green Available, Red Occupied,
              Orange Reserved, Grey Maintenance
            </p>
          </div>

          <div className="queue-controls">
            <input
              type="text"
              className="queue-dept-select"
              placeholder="Search bed or patient..."
              value={searchTerm}
              onChange={(e) => setSearchTerm(e.target.value)}
            />
            <select
              className="queue-dept-select"
              aria-label="Filter beds by department"
              value={deptFilter}
              onChange={(e) => setDeptFilter(e.target.value)}
            >
              <option value="ALL">All Departments</option>
              {Array.from(new Set(beds.map((b) => b.department))).map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
            <select
              className="queue-dept-select"
              aria-label="Filter beds by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as 'ALL' | BedStatus)}
            >
              <option value="ALL">All Statuses</option>
              <option value="available">Available</option>
              <option value="occupied">Occupied</option>
              <option value="held">Reserved</option>
              <option value="maintenance">Under Maintenance</option>
            </select>
          </div>
        </header>

        {isAdmin ? (
          <div className="bed-admin-forms">
            <form className="bed-mini-form" onSubmit={handleAddDepartment}>
              <input
                type="text"
                className="form-input"
                placeholder="Dept code (e.g. ICU)"
                value={deptCode}
                onChange={(e) => setDeptCode(e.target.value)}
                required
              />
              <input
                type="text"
                className="form-input"
                placeholder="Department name"
                value={deptName}
                onChange={(e) => setDeptName(e.target.value)}
                required
              />
              <button type="submit" className="queue-refresh-btn" disabled={busy}>
                + Add Dept
              </button>
            </form>

            <form className="bed-register-grid" onSubmit={handleAddBed}>
              <input
                type="text"
                className="form-input"
                placeholder="Bed code (e.g. ICU-201)"
                value={bedCode}
                onChange={(e) => setBedCode(e.target.value)}
                required
              />
              <select
                className="form-select"
                value={bedDept || deptNames[0]}
                onChange={(e) => setBedDept(e.target.value)}
              >
                {deptNames.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
              <select
                className="form-select"
                value={bedCategory}
                onChange={(e) => setBedCategory(e.target.value)}
              >
                <option value="Emergency">Emergency</option>
                <option value="Critical Care">Critical Care</option>
                <option value="Cardiac">Cardiac</option>
                <option value="Standard">Standard</option>
              </select>
              <input
                type="text"
                className="form-input"
                placeholder="Type (e.g. Ventilator)"
                value={bedType}
                onChange={(e) => setBedType(e.target.value)}
              />
              <input
                type="text"
                className="form-input"
                placeholder="Floor / Ward"
                value={floorWard}
                onChange={(e) => setFloorWard(e.target.value)}
              />
              <button type="submit" className="btn-primary bed-add-btn" disabled={busy}>
                Register Bed
              </button>
            </form>
          </div>
        ) : null}

        {loading && beds.length === 0 ? (
          <p className="queue-empty">Loading bed inventory&hellip;</p>
        ) : filteredBeds.length === 0 ? (
          <p className="queue-empty">
            No physical beds match the current filter. Register beds above (or use the optional dev sample button when empty).
          </p>
        ) : (
          <div className="visual-bed-grid">
            {filteredBeds.map((bed) => {
              const bedBundle = bundleMaps.byBedId.get(bed.id)
              return (
              <article key={bed.id} className={`visual-bed-card visual-bed-card--${bed.status}`}>
                <div className="visual-bed-top">
                  <span className="visual-bed-code">{bed.bed_code}</span>
                  <span className={`visual-bed-pill visual-bed-pill--${bed.status}`}>
                    {BED_STATUS_LABELS[bed.status]}
                  </span>
                </div>
                <p className="visual-bed-dept">{bed.department}</p>
                <p className="visual-bed-meta">
                  {bed.bed_category} &middot; {bed.bed_type}
                </p>
                <p className="visual-bed-meta">{bed.floor_or_ward}</p>
                {bedBundle ? (
                  <p className="eq-reserved-note">
                    {bedBundle.status === 'confirmed' ? 'Bundle Confirmed' : 'Bundle Hold'}:{' '}
                    {bedBundle.bundle_code}
                  </p>
                ) : null}
                {bed.current_patient_name ? (
                  <p className="visual-bed-patient">
                    Patient: <strong>{bed.current_patient_name}</strong> ({bed.current_patient_code})
                  </p>
                ) : null}
                {canAllocate ? (
                  <div className="visual-bed-actions">
                    {bed.status === 'occupied' ? (
                      <>
                        <button
                          type="button"
                          className="queue-refresh-btn"
                          onClick={() => {
                            setDischargeTarget(bed)
                            setCleaningChecked(false)
                          }}
                        >
                          Discharge
                        </button>
                        <button
                          type="button"
                          className="queue-refresh-btn"
                          onClick={() => {
                            setTransferTarget(bed)
                            setDestBedId('')
                          }}
                        >
                          Transfer
                        </button>
                      </>
                    ) : null}
                    {bed.status === 'held' ? (
                      bedBundle && onAllocateBundle && bed.current_encounter_id ? (
                        <button
                          type="button"
                          className="staff-act-btn staff-act-btn--approve"
                          disabled={busy}
                          onClick={() => {
                            void fetchEncounterById(bed.current_encounter_id as string)
                              .then((enc) => onAllocateBundle(enc))
                              .catch((err) =>
                                setError(
                                  err instanceof ApiError
                                    ? err.message
                                    : 'Unable to open bundle hold.',
                                ),
                              )
                          }}
                        >
                          Manage Hold
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="queue-refresh-btn"
                          disabled={busy}
                          onClick={() => void handleReleaseHold(bed)}
                        >
                          Release Hold
                        </button>
                      )
                    ) : null}
                    {bed.status === 'available' || bed.status === 'maintenance' ? (
                      <>
                        <button
                          type="button"
                          className="queue-refresh-btn"
                          disabled={busy}
                          onClick={() => void handleToggleMaintenance(bed)}
                        >
                          {bed.status === 'maintenance' ? 'Set Available' : 'Maintenance'}
                        </button>
                        {isAdmin ? (
                          <button
                            type="button"
                            className="queue-refresh-btn"
                            disabled={busy}
                            onClick={() => void handleRemoveBed(bed)}
                          >
                            Remove
                          </button>
                        ) : null}
                      </>
                    ) : null}
                    {isSupervisor ? (
                      <button
                        type="button"
                        className="queue-refresh-btn"
                        disabled={busy}
                        onClick={() => {
                          setOverrideTarget(bed)
                          setOverrideAction(
                            bed.status === 'maintenance' ? 'set_available' : 'set_maintenance',
                          )
                          setOverrideReason('')
                        }}
                      >
                        Override
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </article>
              )
            })}
          </div>
        )}
      </section>

      {/* 3. Department Occupancy */}
      <section className="dash-panel" aria-labelledby="dept-occ-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="dept-occ-title" className="dash-panel-title">
              3. Department Occupancy
            </h2>
            <p className="dash-panel-sub">Department-wise bed capacity and occupancy</p>
          </div>
        </header>
        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Department</th>
                <th>Total</th>
                <th>Available</th>
                <th>Occupied</th>
                <th>Reserved</th>
                <th>Maintenance</th>
                <th>Occupancy</th>
              </tr>
            </thead>
            <tbody>
              {departments.length > 0 ? (
                departments.map((d) => (
                  <tr key={d.id}>
                    <td><strong>{d.name}</strong> ({d.code})</td>
                    <td>{d.total_beds}</td>
                    <td>{d.available_beds}</td>
                    <td>{d.occupied_beds}</td>
                    <td>{d.reserved_beds}</td>
                    <td>{d.maintenance_beds}</td>
                    <td>{d.occupancy_percentage}%</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="queue-empty">
                    No departments configured yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* 4. Patient Waiting List */}
      <section className="dash-panel" aria-labelledby="waiting-list-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="waiting-list-title" className="dash-panel-title">
              4. Patient Waiting List
            </h2>
            <p className="dash-panel-sub">
              Ordered strictly by staff-assigned clinical priority (P1&ndash;P4) and wait time
            </p>
          </div>
        </header>
        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Pos.</th>
                <th>Patient ID</th>
                <th>Patient Name</th>
                <th>Required Department</th>
                <th>Bed Type</th>
                <th>Priority</th>
                <th>Wait Time</th>
                <th>Status</th>
                {canAllocate ? <th>Action</th> : null}
              </tr>
            </thead>
            <tbody>
              {waitingList.length > 0 ? (
                waitingList.map((w) => {
                  const encBundle = bundleMaps.byEncounterId.get(w.encounter_id)
                  return (
                  <tr key={w.id}>
                    <td>{w.queue_position ?? '—'}</td>
                    <td className="queue-id">{w.patient_code}</td>
                    <td><strong>{w.patient_name}</strong></td>
                    <td>{w.required_department}</td>
                    <td>{w.required_bed_type}</td>
                    <td>
                      <span className={`queue-priority queue-priority--${w.clinical_priority}`}>
                        {w.clinical_priority}
                      </span>
                    </td>
                    <td>{w.waiting_minutes} min</td>
                    <td>
                      <span className={`bed-alloc-badge bed-alloc-badge--${w.status === 'bed_available' ? 'held' : w.status === 'allocated' ? 'assigned' : 'awaiting_bed'}`}>
                        {w.status_label}
                      </span>
                      {encBundle ? (
                        <span className="queue-bundle-meta">
                          <span className={`bundle-status-pill bundle-status-pill--${encBundle.status}`}>
                            {formatBundleStatusLabel(encBundle.status)} &middot; {encBundle.bundle_code}
                          </span>
                        </span>
                      ) : null}
                    </td>
                    {canAllocate ? (
                      <td>
                        <div style={{ display: 'flex', gap: '0.35rem', flexWrap: 'wrap' }}>
                        {w.status === 'waiting' || w.status === 'bed_available' ? (
                          <>
                            <button
                              type="button"
                              className="queue-refresh-btn"
                              onClick={() => void handleAssignFromWaiting(w)}
                            >
                              Assign Bed
                            </button>
                            {onAllocateBundle ? (
                              <button
                                type="button"
                                className="staff-act-btn staff-act-btn--approve"
                                onClick={() => void handleOpenBundleFromWaiting(w)}
                              >
                                {encBundle?.status === 'held'
                                  ? 'Manage Bundle'
                                  : 'Allocate Resource Bundle'}
                              </button>
                            ) : null}
                            <button
                              type="button"
                              className="queue-refresh-btn"
                              disabled={busy}
                              onClick={() => void handleCancelWaiting(w.id)}
                            >
                              Cancel
                            </button>
                          </>
                        ) : (
                          <span>&mdash;</span>
                        )}
                        </div>
                      </td>
                    ) : null}
                  </tr>
                  )
                })
              ) : (
                <tr>
                  <td colSpan={canAllocate ? 9 : 8} className="queue-empty">
                    No patients currently on the bed waiting list.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* 5. Resource Bundle Holds & Confirmations */}
      <ResourceBundlesPanel
        title="5. Resource Bundle Allocations"
        bundles={bundles}
        userRole={userRole}
        onChanged={reload}
      />

      {/* 6. Bed Allocation History */}
      <section className="dash-panel" aria-labelledby="bed-history-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="bed-history-title" className="dash-panel-title">
              6. Bed Allocation History
            </h2>
            <p className="dash-panel-sub">Audit log of reservations, allocations, transfers, and discharges</p>
          </div>
        </header>
        <div className="queue-table-wrap">
          <table className="queue-table">
            <thead>
              <tr>
                <th>Action</th>
                <th>Patient</th>
                <th>Previous Bed</th>
                <th>New Bed</th>
                <th>Staff Responsible</th>
                <th>Allocated At</th>
                <th>Ended At</th>
              </tr>
            </thead>
            <tbody>
              {history.length > 0 ? (
                history.map((h) => (
                  <tr key={h.id}>
                    <td style={{ textTransform: 'capitalize' }}><strong>{h.action.replace('_', ' ')}</strong></td>
                    <td>{h.patient_name ? `${h.patient_name} (${h.patient_code})` : '—'}</td>
                    <td className="queue-id">{h.previous_bed_code ?? '—'}</td>
                    <td className="queue-id">{h.new_bed_code ?? '—'}</td>
                    <td>{h.staff_name}</td>
                    <td>{fmtDateTime(h.allocated_at ?? h.created_at)}</td>
                    <td>{fmtDateTime(h.ended_at)}</td>
                  </tr>
                ))
              ) : (
                <tr>
                  <td colSpan={7} className="queue-empty">
                    No bed allocation history recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Discharge Modal */}
      {dischargeTarget ? (
        <div className="detail-modal-backdrop" role="dialog" aria-modal="true" onClick={() => setDischargeTarget(null)}>
          <div className="detail-modal" onClick={(e) => e.stopPropagation()}>
            <header className="detail-modal-header">
              <div>
                <h2 className="detail-modal-title">Discharge Patient &amp; Release Bed</h2>
                <p className="detail-modal-code">
                  {dischargeTarget.bed_code} &middot; {dischargeTarget.current_patient_name}
                </p>
              </div>
              <button type="button" className="detail-modal-close" onClick={() => setDischargeTarget(null)}>
                <CloseIcon size={18} />
              </button>
            </header>
            <div className="detail-modal-body">
              <label style={{ display: 'flex', gap: '0.6rem', alignItems: 'center', fontSize: '0.9rem' }}>
                <input
                  type="checkbox"
                  checked={cleaningChecked}
                  onChange={(e) => setCleaningChecked(e.target.checked)}
                />
                <span>Confirm bed cleaning and readiness check completed.</span>
              </label>
            </div>
            <footer className="detail-modal-footer">
              <button type="button" className="queue-refresh-btn" onClick={() => setDischargeTarget(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn-primary bed-action-btn"
                disabled={!cleaningChecked || busy}
                onClick={() => void handleConfirmDischarge()}
              >
                Confirm Discharge
              </button>
            </footer>
          </div>
        </div>
      ) : null}

      {/* Transfer Modal */}
      {overrideTarget ? (
        <div className="detail-modal-backdrop" role="dialog" aria-modal="true" onClick={() => setOverrideTarget(null)}>
          <div className="detail-modal" onClick={(e) => e.stopPropagation()}>
            <header className="detail-modal-header">
              <div>
                <h2 className="detail-modal-title">Supervisor Bed Override</h2>
                <p className="detail-modal-code">
                  {overrideTarget.bed_code} &middot; {overrideTarget.department} ({BED_STATUS_LABELS[overrideTarget.status]})
                </p>
              </div>
              <button type="button" className="detail-modal-close" onClick={() => setOverrideTarget(null)}>
                <CloseIcon size={18} />
              </button>
            </header>
            <div className="detail-modal-body" style={{ display: 'flex', flexDirection: 'column', gap: '0.8rem' }}>
              {overrideTarget.status === 'occupied' || overrideTarget.status === 'held' ? (
                <AlertBanner
                  variant="warning"
                  title="Occupied or held bed cannot be overridden"
                  message="Existing patient assignments and active holds are protected and will be rejected with HTTP 409. Submitting logs a rejected audit entry."
                />
              ) : null}
              <div className="form-field">
                <label className="form-label" htmlFor="override-action-select">
                  Override Action
                </label>
                <select
                  id="override-action-select"
                  className="form-select"
                  value={overrideAction}
                  disabled={busy}
                  onChange={(e) => setOverrideAction(e.target.value as 'set_available' | 'set_maintenance')}
                >
                  <option value="set_maintenance">Set Under Maintenance</option>
                  <option value="set_available">Set Available</option>
                </select>
              </div>
              <div className="form-field">
                <label className="form-label" htmlFor="override-reason-input">
                  Mandatory Override Reason (min 5 characters)
                </label>
                <textarea
                  id="override-reason-input"
                  className="form-input"
                  rows={3}
                  placeholder="Enter operational reason for this supervisor override..."
                  value={overrideReason}
                  disabled={busy}
                  onChange={(e) => setOverrideReason(e.target.value)}
                />
              </div>
            </div>
            <footer className="detail-modal-footer">
              <button type="button" className="queue-refresh-btn" onClick={() => setOverrideTarget(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn-primary bed-action-btn"
                disabled={busy || overrideReason.trim().length < 5}
                onClick={() => void handleConfirmOverride()}
              >
                {busy ? 'Submitting...' : 'Submit Override'}
              </button>
            </footer>
          </div>
        </div>
      ) : null}

      {transferTarget ? (
        <div className="detail-modal-backdrop" role="dialog" aria-modal="true" onClick={() => setTransferTarget(null)}>
          <div className="detail-modal" onClick={(e) => e.stopPropagation()}>
            <header className="detail-modal-header">
              <div>
                <h2 className="detail-modal-title">Transfer Patient Bed</h2>
                <p className="detail-modal-code">
                  From {transferTarget.bed_code} ({transferTarget.department}) &middot;{' '}
                  {transferTarget.current_patient_name}
                </p>
              </div>
              <button type="button" className="detail-modal-close" onClick={() => setTransferTarget(null)}>
                <CloseIcon size={18} />
              </button>
            </header>
            <div className="detail-modal-body">
              {availableTransferBeds.length === 0 ? (
                <p className="queue-empty">No available destination beds right now.</p>
              ) : (
                <select
                  className="form-select"
                  value={destBedId}
                  onChange={(e) => setDestBedId(e.target.value)}
                >
                  <option value="">Select destination bed...</option>
                  {availableTransferBeds.map((b) => (
                    <option key={b.id} value={b.id}>
                      {b.bed_code} &mdash; {b.department} ({b.bed_category} / {b.bed_type})
                    </option>
                  ))}
                </select>
              )}
            </div>
            <footer className="detail-modal-footer">
              <button type="button" className="queue-refresh-btn" onClick={() => setTransferTarget(null)}>
                Cancel
              </button>
              <button
                type="button"
                className="btn-primary bed-action-btn"
                disabled={!destBedId || busy}
                onClick={() => void handleConfirmTransfer()}
              >
                Confirm Transfer
              </button>
            </footer>
          </div>
        </div>
      ) : null}
    </div>
  )
}
