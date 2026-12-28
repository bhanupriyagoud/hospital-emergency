import { useCallback, useEffect, useMemo, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { ApiError } from '../../services/api.ts'
import { fetchDepartments } from '../../services/bedService.ts'
import {
  createConsumable,
  createEquipmentCategory,
  fetchConsumables,
  fetchEquipmentAlerts,
  fetchEquipmentAssignments,
  fetchEquipmentCategories,
  fetchEquipmentDevices,
  fetchEquipmentHistory,
  fetchEquipmentSummary,
  fetchMaintenanceRecords,
  updateConsumable,
  updateMaintenanceRecord,
} from '../../services/equipmentService.ts'
import { fetchEncounters } from '../../services/patientService.ts'
import {
  buildActiveResourceMaps,
  fetchResourceBundles,
} from '../../services/resourceBundleService.ts'
import type {
  ConsumableStockResponse,
  EncounterResponse,
  EquipmentAlertItem,
  EquipmentAssignmentResponse,
  EquipmentAuditHistoryResponse,
  EquipmentCategoryResponse,
  EquipmentDeviceResponse,
  EquipmentStatus,
  EquipmentSummaryResponse,
  HospitalRole,
  MaintenanceRecordResponse,
  ResourceBundleResponse,
} from '../../types/api.ts'
import {
  AssignEquipmentModal,
  DeviceDetailModal,
  DeviceFormModal,
  MaintenanceModal,
  ReturnInspectModal,
} from './EquipmentModals.tsx'
import { EquipmentFlipCard } from './EquipmentFlipCard.tsx'
import { EquipmentGalleryModal } from './EquipmentGalleryModal.tsx'
import { EquipmentRequestsSection } from './EquipmentRequestsSection.tsx'
import { HospitalEquipmentGallery } from './HospitalEquipmentGallery.tsx'

type TabId = 'inventory' | 'assignments' | 'maintenance' | 'alerts' | 'history'

const FALLBACK_DEPTS = [
  'Emergency Dept (ED)',
  'Intensive Care (ICU)',
  'Cardiac Care (CCU)',
  'General Ward',
]

function fmtDT(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function EquipmentManagementWorkspace({
  userRole,
  refreshToken,
  onDataChanged,
}: {
  userRole: HospitalRole
  refreshToken: number
  onDataChanged: () => void
}) {
  const isAdmin =
    userRole === 'administrator' ||
    userRole === 'emergency_coordinator' ||
    userRole === 'supply_manager'
  const canOperate = isAdmin || userRole === 'physician' || userRole === 'triage_nurse'

  const [tab, setTab] = useState<TabId>('inventory')
  const [summary, setSummary] = useState<EquipmentSummaryResponse | null>(null)
  const [categories, setCategories] = useState<EquipmentCategoryResponse[]>([])
  const [devices, setDevices] = useState<EquipmentDeviceResponse[]>([])
  const [assignments, setAssignments] = useState<EquipmentAssignmentResponse[]>([])
  const [maintenance, setMaintenance] = useState<MaintenanceRecordResponse[]>([])
  const [consumables, setConsumables] = useState<ConsumableStockResponse[]>([])
  const [alerts, setAlerts] = useState<EquipmentAlertItem[]>([])
  const [history, setHistory] = useState<EquipmentAuditHistoryResponse[]>([])
  const [encounters, setEncounters] = useState<EncounterResponse[]>([])
  const [bundles, setBundles] = useState<ResourceBundleResponse[]>([])
  const [departments, setDepartments] = useState<string[]>(FALLBACK_DEPTS)

  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [tick, setTick] = useState(0)

  // Inventory filters
  const [search, setSearch] = useState('')
  const [deptFilter, setDeptFilter] = useState('ALL')
  const [catFilter, setCatFilter] = useState('ALL')
  const [statusFilter, setStatusFilter] = useState<'ALL' | EquipmentStatus>('ALL')

  // History filters
  const [histQuery, setHistQuery] = useState('')
  const [histFrom, setHistFrom] = useState('')
  const [histTo, setHistTo] = useState('')

  // Add category inline form
  const [newCatName, setNewCatName] = useState('')

  // Consumable add inline form
  const [cCode, setCCode] = useState('')
  const [cName, setCName] = useState('')
  const [cUnit, setCUnit] = useState('units')
  const [cQty, setCQty] = useState('0')
  const [cMin, setCMin] = useState('10')
  const [cDept, setCDept] = useState(FALLBACK_DEPTS[0])
  const [cExpiry, setCExpiry] = useState('')
  const [cSupplier, setCSupplier] = useState('')

  // Modals
  const [formDevice, setFormDevice] = useState<EquipmentDeviceResponse | null | 'new'>(null)
  const [assignDevice, setAssignDevice] = useState<EquipmentDeviceResponse | null>(null)
  const [returnInspect, setReturnInspect] = useState<{
    mode: 'return' | 'inspect'
    device: EquipmentDeviceResponse
  } | null>(null)
  const [maintDevice, setMaintDevice] = useState<EquipmentDeviceResponse | null>(null)
  const [detailId, setDetailId] = useState<string | null>(null)
  const [gallerySelection, setGallerySelection] = useState<{
    name: string
    image: string
  } | null>(null)

  const reload = useCallback((msg?: string) => {
    if (msg) setNotice(msg)
    setTick((t) => t + 1)
    onDataChanged()
  }, [onDataChanged])

  useEffect(() => {
    const controller = new AbortController()
    const { signal } = controller
    const load = async () => {
      setError(null)
      try {
        const [sum, cats, devs, asgn, maint, cons, alts, hist, encs, depts, bundleRows] =
          await Promise.all([
            fetchEquipmentSummary(signal),
            fetchEquipmentCategories(signal),
            fetchEquipmentDevices({}, signal),
            fetchEquipmentAssignments(false, signal),
            fetchMaintenanceRecords(signal),
            fetchConsumables(signal),
            fetchEquipmentAlerts(signal),
            fetchEquipmentHistory(
              { q: histQuery || undefined, date_from: histFrom || undefined, date_to: histTo || undefined },
              signal,
            ),
            fetchEncounters({ activeOnly: true }, signal),
            fetchDepartments(signal),
            fetchResourceBundles({}, signal).catch(() => []),
          ])
        setSummary(sum)
        setCategories(cats)
        setDevices(devs)
        setAssignments(asgn)
        setMaintenance(maint)
        setConsumables(cons)
        setAlerts(alts)
        setHistory(hist)
        setEncounters(encs)
        setBundles(Array.isArray(bundleRows) ? bundleRows : [])
        const names = Array.from(new Set([...depts.map((d) => d.name), ...FALLBACK_DEPTS]))
        setDepartments(names)
      } catch (err) {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load equipment data.')
      } finally {
        if (!signal.aborted) setLoading(false)
      }
    }
    void load()
    return () => controller.abort()
  }, [tick, refreshToken, histQuery, histFrom, histTo])

  const bundleMaps = useMemo(() => buildActiveResourceMaps(bundles), [bundles])

  const filteredDevices = useMemo(() => {
    const q = search.trim().toLowerCase()
    return devices.filter((d) => {
      if (deptFilter !== 'ALL' && d.department !== deptFilter) return false
      if (catFilter !== 'ALL' && d.category !== catFilter) return false
      if (statusFilter !== 'ALL' && d.status !== statusFilter) return false
      if (q) {
        const hay = `${d.equipment_code} ${d.name} ${d.category} ${d.department} ${d.location} ${d.serial_number ?? ''}`.toLowerCase()
        if (!hay.includes(q)) return false
      }
      return true
    })
  }, [devices, search, deptFilter, catFilter, statusFilter])

  const handleAddCategory = async (e: FormEvent) => {
    e.preventDefault()
    if (!newCatName.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      await createEquipmentCategory({ name: newCatName.trim() })
      setNewCatName('')
      reload('Equipment category added.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not add category.')
    } finally {
      setBusy(false)
    }
  }

  const handleAddConsumable = async (e: FormEvent) => {
    e.preventDefault()
    if (!cCode.trim() || !cName.trim() || busy) return
    setBusy(true)
    setError(null)
    try {
      await createConsumable({
        item_code: cCode.trim(),
        name: cName.trim(),
        category: 'Oxygen Supplies',
        unit: cUnit.trim() || 'units',
        available_quantity: Math.max(0, Number(cQty) || 0),
        minimum_stock_level: Math.max(0, Number(cMin) || 0),
        department: cDept,
        expiry_date: cExpiry || undefined,
        supplier_name: cSupplier.trim() || undefined,
      })
      setCCode('')
      setCName('')
      setCQty('0')
      setCMin('10')
      setCExpiry('')
      setCSupplier('')
      reload('Consumable stock record saved.')
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not save consumable stock.')
    } finally {
      setBusy(false)
    }
  }

  const handleAdjustStock = async (item: ConsumableStockResponse, delta: number) => {
    const nextQty = Math.max(0, item.available_quantity + delta)
    setBusy(true)
    try {
      await updateConsumable(item.id, { available_quantity: nextQty })
      reload(`Updated ${item.item_code} stock to ${nextQty} ${item.unit}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update stock.')
    } finally {
      setBusy(false)
    }
  }

  const handleCompleteMaintenance = async (rec: MaintenanceRecordResponse) => {
    setBusy(true)
    try {
      await updateMaintenanceRecord(rec.id, {
        status: 'completed',
        resolution_notes: 'Completed via Maintenance Management.',
        restore_available: true,
      })
      reload(`Completed maintenance for ${rec.equipment_code}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Could not update maintenance.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="dash-module-view">
      {error ? <AlertBanner variant="error" title="Equipment operation failed" message={error} /> : null}
      {notice ? <AlertBanner variant="notice" title="Updated" message={notice} /> : null}

      {/* Section 1: Equipment Availability Dashboard */}
      <section className="dash-panel" aria-labelledby="eq-overview-title">
        <header className="dash-panel-header">
          <div>
            <h2 id="eq-overview-title" className="dash-panel-title">1. Equipment Availability</h2>
            <p className="dash-panel-sub">Hospital equipment status and readiness summary</p>
          </div>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.5rem' }}>
            {isAdmin ? (
              <button type="button" className="btn-primary bed-action-btn" onClick={() => setFormDevice('new')}>
                + Add Equipment
              </button>
            ) : null}
          </div>
        </header>

        <div className="eq-kpi-grid">
          <div className="eq-kpi-card">
            <div className="eq-kpi-label">Total Equipment</div>
            <div className="eq-kpi-value">{summary?.total_equipment ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--available">
            <div className="eq-kpi-label">Available</div>
            <div className="eq-kpi-value">{summary?.available_equipment ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--in_use">
            <div className="eq-kpi-label">Currently In Use</div>
            <div className="eq-kpi-value">{summary?.in_use_equipment ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--reserved">
            <div className="eq-kpi-label">Reserved</div>
            <div className="eq-kpi-value">{summary?.reserved_equipment ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--maintenance">
            <div className="eq-kpi-label">Under Maintenance</div>
            <div className="eq-kpi-value">{summary?.under_maintenance_equipment ?? 0}</div>
          </div>
          <div className="eq-kpi-card eq-kpi-card--unavailable">
            <div className="eq-kpi-label">Out of Service / Pending</div>
            <div className="eq-kpi-value">
              {(summary?.unavailable_equipment ?? 0) + (summary?.pending_inspection_equipment ?? 0)}
            </div>
          </div>
        </div>
      </section>

      {/* Workspace Navigation Tabs */}
      <div className="eq-section-tabs" role="tablist" aria-label="Equipment sections">
        <button type="button" role="tab" className={`eq-tab-btn${tab === 'inventory' ? ' eq-tab-btn--active' : ''}`} onClick={() => setTab('inventory')}>
          2. Equipment Inventory ({devices.length})
        </button>
        <button type="button" role="tab" className={`eq-tab-btn${tab === 'assignments' ? ' eq-tab-btn--active' : ''}`} onClick={() => setTab('assignments')}>
          3. Equipment Assignment ({assignments.filter((a) => a.status === 'active').length} active)
        </button>
        <button type="button" role="tab" className={`eq-tab-btn${tab === 'maintenance' ? ' eq-tab-btn--active' : ''}`} onClick={() => setTab('maintenance')}>
          4. Maintenance Management ({maintenance.filter((m) => m.status !== 'completed' && m.status !== 'cancelled').length} open)
        </button>
        <button type="button" role="tab" className={`eq-tab-btn${tab === 'alerts' ? ' eq-tab-btn--active' : ''}`} onClick={() => setTab('alerts')}>
          5. Equipment Alerts & Stock ({alerts.length})
        </button>
        <button type="button" role="tab" className={`eq-tab-btn${tab === 'history' ? ' eq-tab-btn--active' : ''}`} onClick={() => setTab('history')}>
          6. Equipment History ({history.length})
        </button>
      </div>

      {loading ? (
        <section className="dash-panel"><p className="queue-empty">Loading equipment records&hellip;</p></section>
      ) : null}

      {/* Section 2: Equipment Inventory */}
      {!loading && tab === 'inventory' ? (
        <section className="dash-panel">
          <header className="dash-panel-header">
            <div>
              <h2 className="dash-panel-title">Equipment Inventory</h2>
              <p className="dash-panel-sub">Green: Available &middot; Orange: In Use &middot; Red: Under Maintenance &middot; Grey: Out of Service &mdash; Hover or tap any card to flip</p>
            </div>
          </header>

          <div className="intake-grid" style={{ marginBottom: '0.9rem' }}>
            <input className="form-input" placeholder="Search ID, name, serial, location..." value={search} onChange={(e) => setSearch(e.target.value)} />
            <select className="form-select" value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
              <option value="ALL">All Departments</option>
              {departments.map((d) => <option key={d} value={d}>{d}</option>)}
            </select>
            <select className="form-select" value={catFilter} onChange={(e) => setCatFilter(e.target.value)}>
              <option value="ALL">All Categories</option>
              {categories.map((c) => <option key={c.id} value={c.name}>{c.name} ({c.device_count})</option>)}
            </select>
            <select className="form-select" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value as 'ALL' | EquipmentStatus)}>
              <option value="ALL">All Statuses</option>
              <option value="available">Available</option>
              <option value="in_use">In Use</option>
              <option value="reserved">Reserved</option>
              <option value="under_maintenance">Under Maintenance</option>
              <option value="pending_inspection">Pending Inspection</option>
              <option value="unavailable">Out of Service</option>
            </select>
          </div>

          {isAdmin ? (
            <form onSubmit={handleAddCategory} style={{ display: 'flex', gap: '0.5rem', marginBottom: '1rem', flexWrap: 'wrap' }}>
              <input className="form-input" style={{ maxWidth: 260 }} placeholder="Add custom category..." value={newCatName} onChange={(e) => setNewCatName(e.target.value)} />
              <button type="submit" className="queue-refresh-btn" disabled={busy}>+ Add Category</button>
            </form>
          ) : null}

          {filteredDevices.length === 0 ? (
            <div className="eq-empty-state">
              <div className="eq-empty-title">No Medical Equipment Found</div>
              <p className="eq-empty-sub">
                {devices.length === 0
                  ? 'No medical equipment has been added yet. Add your hospital equipment inventory to start tracking availability, assignments, and maintenance.'
                  : 'No equipment matches your current search or filter selection.'}
              </p>
              {isAdmin ? (
                <div style={{ display: 'flex', gap: '0.6rem', justifyContent: 'center', flexWrap: 'wrap' }}>
                  <button type="button" className="btn-primary bed-action-btn" onClick={() => setFormDevice('new')}>
                    + Add Equipment
                  </button>
                </div>
              ) : null}
            </div>
          ) : (
            <div className="eq-flip-grid">
              {filteredDevices.map((d) => {
                const reservedBundle = bundleMaps.byEquipmentId.get(d.id)
                return (
                <EquipmentFlipCard
                  key={d.id}
                  device={d}
                  isAdmin={isAdmin}
                  canOperate={canOperate}
                  reservedBundleCode={reservedBundle?.bundle_code ?? null}
                  reservedBundleStatus={reservedBundle?.status ?? null}
                  onDetails={(id) => setDetailId(id)}
                  onEdit={(dev) => setFormDevice(dev)}
                  onAssign={(dev) => setAssignDevice(dev)}
                  onReturn={(dev) => setReturnInspect({ mode: 'return', device: dev })}
                  onInspect={(dev) => setReturnInspect({ mode: 'inspect', device: dev })}
                  onMaintenance={(dev) => setMaintDevice(dev)}
                />
                )
              })}
            </div>
          )}
        </section>
      ) : null}

      {/* Section 3: Equipment Assignments */}
      {!loading && tab === 'assignments' ? (
        <section className="dash-panel">
          <header className="dash-panel-header">
            <div>
              <h2 className="dash-panel-title">Equipment Assignment Log</h2>
              <p className="dash-panel-sub">Active and returned assignments to patients, departments, and locations</p>
            </div>
          </header>
          {assignments.length === 0 ? (
            <p className="queue-empty">No equipment assignments recorded yet.</p>
          ) : (
            <div className="queue-table-wrap">
              <table className="queue-table">
                <thead>
                  <tr><th>Equipment</th><th>Assigned To</th><th>Assigned By</th><th>Assigned At</th><th>Status</th><th>Returned / Cleared</th></tr>
                </thead>
                <tbody>
                  {assignments.map((a) => (
                    <tr key={a.id}>
                      <td><strong>{a.equipment_code}</strong><div className="eq-device-meta">{a.equipment_name}</div></td>
                      <td>
                        {a.target_type === 'patient' ? `${a.patient_name ?? ''} (${a.patient_code ?? ''})` : null}
                        {a.target_type === 'department' ? a.target_department : null}
                        {a.target_type === 'location' ? a.target_location : null}
                      </td>
                      <td>{a.assigned_by_name}</td>
                      <td>{fmtDT(a.assigned_at)}</td>
                      <td><span className={`eq-pill eq-pill--${a.status === 'active' ? 'in_use' : 'available'}`}>{a.status}</span></td>
                      <td>{a.returned_at ? `${fmtDT(a.returned_at)}${a.inspected_at ? ' · Cleared' : ' · Pending Inspection'}` : 'Active'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {/* Section 4: Maintenance Management */}
      {!loading && tab === 'maintenance' ? (
        <section className="dash-panel">
          <header className="dash-panel-header">
            <div>
              <h2 className="dash-panel-title">Maintenance Management</h2>
              <p className="dash-panel-sub">Preventive schedules, reported faults, assigned technicians, and repair history</p>
            </div>
          </header>
          {maintenance.length === 0 ? (
            <p className="queue-empty">No maintenance records logged yet. Click &ldquo;Maint.&rdquo; on any device in Inventory to schedule or report a fault.</p>
          ) : (
            <div className="queue-table-wrap">
              <table className="queue-table">
                <thead>
                  <tr><th>Device</th><th>Type</th><th>Description</th><th>Technician</th><th>Scheduled</th><th>Status</th><th>Action</th></tr>
                </thead>
                <tbody>
                  {maintenance.map((m) => (
                    <tr key={m.id}>
                      <td><strong>{m.equipment_code}</strong><div className="eq-device-meta">{m.department}</div></td>
                      <td>{m.maintenance_type_label}</td>
                      <td>{m.description}</td>
                      <td>{m.technician_name}</td>
                      <td>{m.scheduled_date ?? '—'}</td>
                      <td><span className={`eq-pill eq-pill--${m.status === 'completed' ? 'available' : 'under_maintenance'}`}>{m.status_label}</span></td>
                      <td>
                        {canOperate && m.status !== 'completed' && m.status !== 'cancelled' ? (
                          <button type="button" className="eq-card-btn eq-card-btn--primary" disabled={busy} onClick={() => void handleCompleteMaintenance(m)}>
                            Mark Completed
                          </button>
                        ) : '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {/* Section 5: Alerts & Consumable Stock */}
      {!loading && tab === 'alerts' ? (
        <>
          <section className="dash-panel">
            <header className="dash-panel-header">
              <div>
                <h2 className="dash-panel-title">Active Equipment & Stock Alerts</h2>
                <p className="dash-panel-sub">Overdue maintenance, pending inspections, low consumable stock, and expiry warnings</p>
              </div>
            </header>
            {alerts.length === 0 ? (
              <p className="queue-empty">No active alerts right now.</p>
            ) : (
              <div className="eq-alert-list">
                {alerts.map((al) => (
                  <div key={al.id} className={`eq-alert-item eq-alert-item--${al.severity}`}>
                    <strong>{al.title}</strong> ({al.reference_code} &middot; {al.department})
                    <div style={{ fontSize: '0.82rem', marginTop: '0.2rem' }}>{al.message}</div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section className="dash-panel">
            <header className="dash-panel-header">
              <div>
                <h2 className="dash-panel-title">Consumable Stock Inventory</h2>
                <p className="dash-panel-sub">Tracked separately from reusable medical devices (e.g. masks, circuits, oxygen supplies)</p>
              </div>
            </header>
            {isAdmin ? (
              <form className="intake-grid" onSubmit={handleAddConsumable} style={{ marginBottom: '1rem' }}>
                <input className="form-input" placeholder="Item Code (SUP-01)" value={cCode} onChange={(e) => setCCode(e.target.value)} required />
                <input className="form-input" placeholder="Item Name" value={cName} onChange={(e) => setCName(e.target.value)} required />
                <input className="form-input" placeholder="Unit (masks, kits)" value={cUnit} onChange={(e) => setCUnit(e.target.value)} />
                <input className="form-input" type="number" min={0} placeholder="Available Qty" value={cQty} onChange={(e) => setCQty(e.target.value)} />
                <input className="form-input" type="number" min={0} placeholder="Min Stock" value={cMin} onChange={(e) => setCMin(e.target.value)} />
                <select className="form-select" value={cDept} onChange={(e) => setCDept(e.target.value)}>
                  {departments.map((d) => <option key={d} value={d}>{d}</option>)}
                </select>
                <input className="form-input" type="date" value={cExpiry} onChange={(e) => setCExpiry(e.target.value)} />
                <input className="form-input" placeholder="Supplier Name" value={cSupplier} onChange={(e) => setCSupplier(e.target.value)} />
                <button type="submit" className="btn-primary bed-action-btn" disabled={busy}>+ Add Consumable</button>
              </form>
            ) : null}
            {consumables.length === 0 ? (
              <p className="queue-empty">No consumable stock items recorded yet.</p>
            ) : (
              <div className="queue-table-wrap">
                <table className="queue-table">
                  <thead>
                    <tr><th>Item</th><th>Department</th><th>Stock / Min</th><th>Expiry</th><th>Supplier</th><th>Adjust</th></tr>
                  </thead>
                  <tbody>
                    {consumables.map((c) => (
                      <tr key={c.id}>
                        <td><strong>{c.name}</strong><div className="eq-device-meta">{c.item_code}</div></td>
                        <td>{c.department}</td>
                        <td>
                          <span className={`eq-pill eq-pill--${c.low_stock ? 'reserved' : 'available'}`}>
                            {c.available_quantity} / {c.minimum_stock_level} {c.unit}
                          </span>
                        </td>
                        <td>{c.expiry_date ?? '—'}</td>
                        <td>{c.supplier_name ?? '—'}</td>
                        <td>
                          {isAdmin ? (
                            <div style={{ display: 'flex', gap: '0.3rem' }}>
                              <button type="button" className="eq-card-btn" onClick={() => void handleAdjustStock(c, -1)}>-1</button>
                              <button type="button" className="eq-card-btn" onClick={() => void handleAdjustStock(c, 5)}>+5</button>
                            </div>
                          ) : '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      ) : null}

      {/* Section 6: Equipment History */}
      {!loading && tab === 'history' ? (
        <section className="dash-panel">
          <header className="dash-panel-header">
            <div>
              <h2 className="dash-panel-title">Equipment Audit History</h2>
              <p className="dash-panel-sub">Registration, assignment, return, inspection, maintenance, and status changes</p>
            </div>
          </header>
          <div className="intake-grid" style={{ marginBottom: '0.9rem' }}>
            <input className="form-input" placeholder="Search code, event, staff..." value={histQuery} onChange={(e) => setHistQuery(e.target.value)} />
            <input className="form-input" type="date" aria-label="From date" value={histFrom} onChange={(e) => setHistFrom(e.target.value)} />
            <input className="form-input" type="date" aria-label="To date" value={histTo} onChange={(e) => setHistTo(e.target.value)} />
          </div>
          {history.length === 0 ? (
            <p className="queue-empty">No history records match the current filters.</p>
          ) : (
            <div className="queue-table-wrap">
              <table className="queue-table">
                <thead>
                  <tr><th>Date / Time</th><th>Equipment</th><th>Event</th><th>Details</th><th>Staff</th></tr>
                </thead>
                <tbody>
                  {history.map((h) => (
                    <tr key={h.id}>
                      <td>{fmtDT(h.created_at)}</td>
                      <td><strong>{h.equipment_code}</strong><div className="eq-device-meta">{h.equipment_name}</div></td>
                      <td>{h.event_type.replace(/_/g, ' ')}</td>
                      <td>{h.details}</td>
                      <td>{h.staff_name}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {/* Modals */}
      {formDevice !== null ? (
        <DeviceFormModal
          device={formDevice === 'new' ? null : formDevice}
          categories={categories}
          departments={departments}
          onClose={() => setFormDevice(null)}
          onSaved={(msg) => { setFormDevice(null); reload(msg) }}
        />
      ) : null}
      {assignDevice ? (
        <AssignEquipmentModal
          device={assignDevice}
          encounters={encounters}
          departments={departments}
          onClose={() => setAssignDevice(null)}
          onSaved={(msg) => { setAssignDevice(null); reload(msg) }}
        />
      ) : null}
      {returnInspect ? (
        <ReturnInspectModal
          mode={returnInspect.mode}
          device={returnInspect.device}
          onClose={() => setReturnInspect(null)}
          onSaved={(msg) => { setReturnInspect(null); reload(msg) }}
        />
      ) : null}
      {maintDevice ? (
        <MaintenanceModal
          device={maintDevice}
          onClose={() => setMaintDevice(null)}
          onSaved={(msg) => { setMaintDevice(null); reload(msg) }}
        />
      ) : null}
      {detailId ? (
        <DeviceDetailModal deviceId={detailId} onClose={() => setDetailId(null)} />
      ) : null}

      <EquipmentRequestsSection
        userRole={userRole}
        refreshToken={tick + refreshToken}
        onDataChanged={onDataChanged}
      />

      <HospitalEquipmentGallery
        onSelectEquipment={(name, image) =>
          setGallerySelection({ name, image })
        }
      />

      {gallerySelection ? (
        <EquipmentGalleryModal
          categoryName={gallerySelection.name}
          imageUrl={gallerySelection.image}
          userRole={userRole}
          departments={departments}
          encounters={encounters}
          onClose={() => setGallerySelection(null)}
          onDataChanged={(msg) => reload(msg)}
        />
      ) : null}
    </div>
  )
}
