import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CloseIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import {
  assignEquipmentDevice,
  createEquipmentDevice,
  createMaintenanceRecord,
  fetchEquipmentDetail,
  inspectEquipmentDevice,
  returnEquipmentDevice,
  updateEquipmentDevice,
} from '../../services/equipmentService.ts'
import type {
  EncounterResponse,
  EquipmentAssignmentTarget,
  EquipmentCategoryResponse,
  EquipmentDetailResponse,
  EquipmentDeviceResponse,
  EquipmentStatus,
  MaintenanceType,
} from '../../types/api.ts'

function fmtDT(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function DeviceFormModal({
  device,
  categories,
  departments,
  onClose,
  onSaved,
}: {
  device: EquipmentDeviceResponse | null
  categories: readonly EquipmentCategoryResponse[]
  departments: readonly string[]
  onClose: () => void
  onSaved: (message: string) => void
}) {
  const isEdit = device !== null
  const [code, setCode] = useState(device?.equipment_code ?? '')
  const [name, setName] = useState(device?.name ?? '')
  const [category, setCategory] = useState(device?.category ?? categories[0]?.name ?? '')
  const [eqType, setEqType] = useState(device?.equipment_type ?? '')
  const [manufacturer, setManufacturer] = useState(device?.manufacturer ?? '')
  const [modelNumber, setModelNumber] = useState(device?.model_number ?? '')
  const [serialNumber, setSerialNumber] = useState(device?.serial_number ?? '')
  const [department, setDepartment] = useState(device?.department ?? departments[0] ?? '')
  const [location, setLocation] = useState(device?.location ?? '')
  const [purchaseDate, setPurchaseDate] = useState(device?.purchase_date ?? '')
  const [warrantyDate, setWarrantyDate] = useState(device?.warranty_expiry_date ?? '')
  const [lastMaintenance, setLastMaintenance] = useState(device?.last_maintenance_date ?? '')
  const [maintenanceDue, setMaintenanceDue] = useState(device?.maintenance_due_date ?? '')
  const [imageUrl, setImageUrl] = useState(device?.image_url ?? '')
  const [usageDescription, setUsageDescription] = useState(device?.usage_description ?? '')
  const [status, setStatus] = useState<EquipmentStatus>(device?.status ?? 'available')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      if (isEdit) {
        await updateEquipmentDevice(device.id, {
          name: name.trim(),
          category: category.trim(),
          equipment_type: eqType.trim(),
          manufacturer: manufacturer.trim() || undefined,
          model_number: modelNumber.trim() || undefined,
          serial_number: serialNumber.trim() || undefined,
          department: department.trim(),
          location: location.trim(),
          purchase_date: purchaseDate || undefined,
          warranty_expiry_date: warrantyDate || undefined,
          last_maintenance_date: lastMaintenance || undefined,
          maintenance_due_date: maintenanceDue || undefined,
          image_url: imageUrl.trim() || undefined,
          usage_description: usageDescription.trim() || undefined,
          status,
        })
        onSaved(`Updated ${device.equipment_code}.`)
      } else {
        await createEquipmentDevice({
          equipment_code: code.trim(),
          name: name.trim(),
          category: category.trim(),
          equipment_type: eqType.trim(),
          manufacturer: manufacturer.trim() || undefined,
          model_number: modelNumber.trim() || undefined,
          serial_number: serialNumber.trim() || undefined,
          department: department.trim(),
          location: location.trim(),
          purchase_date: purchaseDate || undefined,
          warranty_expiry_date: warrantyDate || undefined,
          last_maintenance_date: lastMaintenance || undefined,
          maintenance_due_date: maintenanceDue || undefined,
          image_url: imageUrl.trim() || undefined,
          usage_description: usageDescription.trim() || undefined,
          status,
        })
        onSaved(`Registered equipment ${code.trim().toUpperCase()}.`)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save equipment.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="detail-modal-backdrop" role="dialog" aria-modal="true">
      <div className="detail-modal eq-modal-wide">
        <header className="detail-modal-header">
          <div>
            <h3 className="detail-modal-title">{isEdit ? `Edit ${device.equipment_code}` : 'Register Medical Equipment'}</h3>
            <p className="detail-modal-code">Hospital equipment inventory record</p>
          </div>
          <button type="button" className="detail-modal-close" onClick={onClose} aria-label="Close"><CloseIcon size={18} /></button>
        </header>
        <form className="detail-modal-body" onSubmit={handleSubmit}>
          {error ? <AlertBanner variant="error" title="Save failed" message={error} /> : null}
          <div className="intake-grid">
            {!isEdit ? (
              <div className="form-field">
                <label className="form-label">Equipment ID *</label>
                <input className="form-input" placeholder="e.g. VENT-006" value={code} onChange={(e) => setCode(e.target.value)} required />
              </div>
            ) : null}
            <div className="form-field">
              <label className="form-label">Equipment Name *</label>
              <input className="form-input" placeholder="e.g. ICU Ventilator Unit" value={name} onChange={(e) => setName(e.target.value)} required />
            </div>
            <div className="form-field">
              <label className="form-label">Category *</label>
              <select className="form-select" value={category} onChange={(e) => setCategory(e.target.value)} required>
                <option value="">Select category</option>
                {categories.map((c) => <option key={c.id} value={c.name}>{c.name}</option>)}
              </select>
            </div>
            <div className="form-field">
              <label className="form-label">Equipment Type *</label>
              <input className="form-input" placeholder="e.g. Mechanical Ventilator" value={eqType} onChange={(e) => setEqType(e.target.value)} required />
            </div>
            <div className="form-field">
              <label className="form-label">Department *</label>
              <input className="form-input" list="eq-dept-list" value={department} onChange={(e) => setDepartment(e.target.value)} required />
              <datalist id="eq-dept-list">{departments.map((d) => <option key={d} value={d} />)}</datalist>
            </div>
            <div className="form-field">
              <label className="form-label">Location *</label>
              <input className="form-input" placeholder="e.g. ICU Bay 2" value={location} onChange={(e) => setLocation(e.target.value)} required />
            </div>
            <div className="form-field">
              <label className="form-label">Manufacturer</label>
              <input className="form-input" value={manufacturer} onChange={(e) => setManufacturer(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="form-label">Model Number</label>
              <input className="form-input" value={modelNumber} onChange={(e) => setModelNumber(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="form-label">Serial Number</label>
              <input className="form-input" value={serialNumber} onChange={(e) => setSerialNumber(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="form-label">Current Status</label>
              <select className="form-select" value={status} onChange={(e) => setStatus(e.target.value as EquipmentStatus)}>
                <option value="available">Available</option>
                <option value="reserved">Reserved</option>
                <option value="under_maintenance">Under Maintenance</option>
                <option value="unavailable">Out of Service</option>
                {isEdit && device.status === 'in_use' ? <option value="in_use">In Use</option> : null}
                {isEdit && device.status === 'pending_inspection' ? <option value="pending_inspection">Pending Inspection</option> : null}
              </select>
            </div>
            <div className="form-field">
              <label className="form-label">Purchase Date</label>
              <input className="form-input" type="date" value={purchaseDate} onChange={(e) => setPurchaseDate(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="form-label">Warranty Expiry Date</label>
              <input className="form-input" type="date" value={warrantyDate} onChange={(e) => setWarrantyDate(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="form-label">Last Maintenance Date</label>
              <input className="form-input" type="date" value={lastMaintenance} onChange={(e) => setLastMaintenance(e.target.value)} />
            </div>
            <div className="form-field">
              <label className="form-label">Maintenance Due Date</label>
              <input className="form-input" type="date" value={maintenanceDue} onChange={(e) => setMaintenanceDue(e.target.value)} />
            </div>
            <div className="form-field intake-field--span2">
              <label className="form-label">Equipment Image Path / URL (Optional — auto-assigned by category)</label>
              <input className="form-input" placeholder="/images/equipment/ventilator.jpg" value={imageUrl} onChange={(e) => setImageUrl(e.target.value)} />
            </div>
            <div className="form-field intake-field--span2">
              <label className="form-label">Description of Equipment Usage (Optional)</label>
              <input className="form-input" placeholder="Brief clinical purpose shown on card back" value={usageDescription} onChange={(e) => setUsageDescription(e.target.value)} />
            </div>
          </div>
          <div className="detail-modal-footer">
            <button type="button" className="queue-refresh-btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn-primary bed-action-btn" disabled={busy}>
              {busy ? 'Saving...' : isEdit ? 'Save Changes' : 'Register Equipment'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function AssignEquipmentModal({
  device,
  encounters,
  departments,
  onClose,
  onSaved,
}: {
  device: EquipmentDeviceResponse
  encounters: readonly EncounterResponse[]
  departments: readonly string[]
  onClose: () => void
  onSaved: (message: string) => void
}) {
  const [targetType, setTargetType] = useState<EquipmentAssignmentTarget>('patient')
  const [encounterId, setEncounterId] = useState(encounters[0]?.id ?? '')
  const [targetDept, setTargetDept] = useState(device.department)
  const [targetLocation, setTargetLocation] = useState('')
  const [expectedReturn, setExpectedReturn] = useState('')
  const [notes, setNotes] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await assignEquipmentDevice(device.id, {
        target_type: targetType,
        encounter_id: targetType === 'patient' ? encounterId || undefined : undefined,
        target_department: targetType === 'department' ? targetDept.trim() : undefined,
        target_location: targetType === 'location' ? targetLocation.trim() : targetLocation.trim() || undefined,
        expected_return_at: expectedReturn ? new Date(expectedReturn).toISOString() : undefined,
        notes: notes.trim() || undefined,
      })
      onSaved(`Assigned ${device.equipment_code} — status is now In Use.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to assign equipment.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="detail-modal-backdrop" role="dialog" aria-modal="true">
      <div className="detail-modal">
        <header className="detail-modal-header">
          <div>
            <h3 className="detail-modal-title">Assign {device.equipment_code}</h3>
            <p className="detail-modal-code">{device.name} &middot; {device.category}</p>
          </div>
          <button type="button" className="detail-modal-close" onClick={onClose} aria-label="Close"><CloseIcon size={18} /></button>
        </header>
        <form className="detail-modal-body" onSubmit={handleSubmit}>
          {error ? <AlertBanner variant="error" title="Assignment failed" message={error} /> : null}
          <div className="form-field">
            <label className="form-label">Assign To</label>
            <select className="form-select" value={targetType} onChange={(e) => setTargetType(e.target.value as EquipmentAssignmentTarget)}>
              <option value="patient">Registered Patient</option>
              <option value="department">Hospital Department</option>
              <option value="location">Specific Hospital Location</option>
            </select>
          </div>
          {targetType === 'patient' ? (
            <div className="form-field">
              <label className="form-label">Registered Patient / Encounter *</label>
              <select className="form-select" value={encounterId} onChange={(e) => setEncounterId(e.target.value)} required>
                <option value="">Select patient...</option>
                {encounters.map((enc) => (
                  <option key={enc.id} value={enc.id}>
                    {enc.patient_name} ({enc.patient_code} &middot; {enc.department})
                  </option>
                ))}
              </select>
            </div>
          ) : null}
          {targetType === 'department' ? (
            <div className="form-field">
              <label className="form-label">Department *</label>
              <input className="form-input" list="assign-dept-list" value={targetDept} onChange={(e) => setTargetDept(e.target.value)} required />
              <datalist id="assign-dept-list">{departments.map((d) => <option key={d} value={d} />)}</datalist>
            </div>
          ) : null}
          <div className="form-field">
            <label className="form-label">{targetType === 'location' ? 'Target Location *' : 'Location (Optional)'}</label>
            <input className="form-input" placeholder="e.g. ICU Bed 4 / Trauma Bay 1" value={targetLocation} onChange={(e) => setTargetLocation(e.target.value)} required={targetType === 'location'} />
          </div>
          <div className="form-field">
            <label className="form-label">Expected Return (Optional)</label>
            <input className="form-input" type="datetime-local" value={expectedReturn} onChange={(e) => setExpectedReturn(e.target.value)} />
          </div>
          <div className="form-field">
            <label className="form-label">Assignment Notes</label>
            <input className="form-input" placeholder="Optional clinical or logistics notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
          </div>
          <div className="detail-modal-footer">
            <button type="button" className="queue-refresh-btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn-primary bed-action-btn" disabled={busy}>
              {busy ? 'Assigning...' : 'Confirm Assignment'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function ReturnInspectModal({
  mode,
  device,
  onClose,
  onSaved,
}: {
  mode: 'return' | 'inspect'
  device: EquipmentDeviceResponse
  onClose: () => void
  onSaved: (message: string) => void
}) {
  const [notes, setNotes] = useState('')
  const [cleaning, setCleaning] = useState(false)
  const [safety, setSafety] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      if (mode === 'return') {
        await returnEquipmentDevice(device.id, notes.trim() || undefined)
        onSaved(`${device.equipment_code} returned — now Pending Inspection before reuse.`)
      } else {
        await inspectEquipmentDevice(device.id, {
          cleaning_confirmed: cleaning,
          safety_check_confirmed: safety,
          notes: notes.trim() || undefined,
        })
        onSaved(`${device.equipment_code} cleared inspection — status is now Available.`)
      }
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Action failed.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="detail-modal-backdrop" role="dialog" aria-modal="true">
      <div className="detail-modal">
        <header className="detail-modal-header">
          <div>
            <h3 className="detail-modal-title">
              {mode === 'return' ? `Return ${device.equipment_code}` : `Inspect & Clear ${device.equipment_code}`}
            </h3>
            <p className="detail-modal-code">{device.name}</p>
          </div>
          <button type="button" className="detail-modal-close" onClick={onClose} aria-label="Close"><CloseIcon size={18} /></button>
        </header>
        <form className="detail-modal-body" onSubmit={handleSubmit}>
          {error ? <AlertBanner variant="error" title="Could not update" message={error} /> : null}
          {mode === 'return' ? (
            <p className="dash-panel-sub">
              Returning this device records the timestamp and sets status to <strong>Pending Inspection</strong>. Cleaning and safety clearance are required before it becomes Available again.
            </p>
          ) : (
            <>
              <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', fontSize: '0.86rem' }}>
                <input type="checkbox" checked={cleaning} onChange={(e) => setCleaning(e.target.checked)} />
                <span>Cleaning and sanitization completed</span>
              </label>
              <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', fontSize: '0.86rem' }}>
                <input type="checkbox" checked={safety} onChange={(e) => setSafety(e.target.checked)} />
                <span>Biomedical safety inspection passed</span>
              </label>
            </>
          )}
          <div className="form-field">
            <label className="form-label">{mode === 'return' ? 'Return Notes' : 'Inspection Notes'}</label>
            <input className="form-input" value={notes} onChange={(e) => setNotes(e.target.value)} placeholder="Optional condition or inspection remarks" />
          </div>
          <div className="detail-modal-footer">
            <button type="button" className="queue-refresh-btn" onClick={onClose}>Cancel</button>
            <button
              type="submit"
              className="btn-primary bed-action-btn"
              disabled={busy || (mode === 'inspect' && !(cleaning && safety))}
            >
              {busy ? 'Saving...' : mode === 'return' ? 'Confirm Return' : 'Clear for Reuse'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function MaintenanceModal({
  device,
  onClose,
  onSaved,
}: {
  device: EquipmentDeviceResponse
  onClose: () => void
  onSaved: (message: string) => void
}) {
  const [mType, setMType] = useState<MaintenanceType>('preventive')
  const [tech, setTech] = useState('')
  const [desc, setDesc] = useState('')
  const [schedDate, setSchedDate] = useState('')
  const [lockOut, setLockOut] = useState(device.status !== 'in_use')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy) return
    setBusy(true)
    setError(null)
    try {
      await createMaintenanceRecord({
        device_id: device.id,
        maintenance_type: mType,
        technician_name: tech.trim(),
        description: desc.trim(),
        scheduled_date: schedDate || undefined,
        mark_under_maintenance: lockOut,
      })
      onSaved(`Maintenance record logged for ${device.equipment_code}.`)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to save maintenance record.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="detail-modal-backdrop" role="dialog" aria-modal="true">
      <div className="detail-modal">
        <header className="detail-modal-header">
          <div>
            <h3 className="detail-modal-title">Maintenance &mdash; {device.equipment_code}</h3>
            <p className="detail-modal-code">{device.name}</p>
          </div>
          <button type="button" className="detail-modal-close" onClick={onClose} aria-label="Close"><CloseIcon size={18} /></button>
        </header>
        <form className="detail-modal-body" onSubmit={handleSubmit}>
          {error ? <AlertBanner variant="error" title="Failed" message={error} /> : null}
          <div className="form-field">
            <label className="form-label">Maintenance Type</label>
            <select className="form-select" value={mType} onChange={(e) => setMType(e.target.value as MaintenanceType)}>
              <option value="preventive">Preventive Maintenance</option>
              <option value="fault_repair">Fault Report / Repair</option>
              <option value="calibration">Calibration</option>
              <option value="inspection">Safety Inspection</option>
            </select>
          </div>
          <div className="form-field">
            <label className="form-label">Assigned Technician *</label>
            <input className="form-input" placeholder="e.g. Biomedical Team A" value={tech} onChange={(e) => setTech(e.target.value)} required />
          </div>
          <div className="form-field">
            <label className="form-label">Description *</label>
            <input className="form-input" placeholder="Describe issue or service checklist" value={desc} onChange={(e) => setDesc(e.target.value)} required />
          </div>
          <div className="form-field">
            <label className="form-label">Scheduled Date</label>
            <input className="form-input" type="date" value={schedDate} onChange={(e) => setSchedDate(e.target.value)} />
          </div>
          <label style={{ display: 'flex', gap: '0.5rem', alignItems: 'center', fontSize: '0.84rem' }}>
            <input type="checkbox" checked={lockOut} disabled={device.status === 'in_use'} onChange={(e) => setLockOut(e.target.checked)} />
            <span>Place device Under Maintenance immediately (blocks patient assignment)</span>
          </label>
          <div className="detail-modal-footer">
            <button type="button" className="queue-refresh-btn" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn-primary bed-action-btn" disabled={busy}>
              {busy ? 'Saving...' : 'Save Record'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

export function DeviceDetailModal({
  deviceId,
  onClose,
}: {
  deviceId: string
  onClose: () => void
}) {
  const [detail, setDetail] = useState<EquipmentDetailResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    fetchEquipmentDetail(deviceId, controller.signal)
      .then(setDetail)
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        setError(err instanceof ApiError ? err.message : 'Unable to load details.')
      })
    return () => controller.abort()
  }, [deviceId])

  return (
    <div className="detail-modal-backdrop" role="dialog" aria-modal="true">
      <div className="detail-modal eq-modal-wide">
        <header className="detail-modal-header">
          <div>
            <h3 className="detail-modal-title">{detail ? detail.device.name : 'Equipment Details'}</h3>
            <p className="detail-modal-code">{detail ? `${detail.device.equipment_code} · ${detail.device.category}` : 'Loading...'}</p>
          </div>
          <button type="button" className="detail-modal-close" onClick={onClose} aria-label="Close"><CloseIcon size={18} /></button>
        </header>
        <div className="detail-modal-body">
          {error ? <AlertBanner variant="error" title="Error" message={error} /> : null}
          {detail ? (
            <>
              <dl className="detail-grid">
                <div><dt>Status</dt><dd><span className={`eq-pill eq-pill--${detail.device.status}`}>{detail.device.status_label}</span></dd></div>
                <div><dt>Department / Location</dt><dd>{detail.device.department} &middot; {detail.device.location}</dd></div>
                <div><dt>Manufacturer / Model</dt><dd>{detail.device.manufacturer ?? '—'} {detail.device.model_number ?? ''}</dd></div>
                <div><dt>Serial Number</dt><dd>{detail.device.serial_number ?? '—'}</dd></div>
                <div><dt>Purchase Date</dt><dd>{detail.device.purchase_date ?? '—'}</dd></div>
                <div><dt>Warranty / Maint. Due</dt><dd>{detail.device.warranty_expiry_date ?? '—'} / {detail.device.maintenance_due_date ?? '—'}</dd></div>
              </dl>
              <div>
                <h4 className="dash-panel-title" style={{ fontSize: '0.88rem', marginBottom: '0.4rem' }}>Recent Audit History</h4>
                {detail.history.length === 0 ? (
                  <p className="queue-empty">No history events recorded yet.</p>
                ) : (
                  <div className="queue-table-wrap">
                    <table className="queue-table">
                      <thead><tr><th>Event</th><th>Details</th><th>Staff</th><th>Date</th></tr></thead>
                      <tbody>
                        {detail.history.slice(0, 12).map((h) => (
                          <tr key={h.id}>
                            <td>{h.event_type.replace(/_/g, ' ')}</td>
                            <td>{h.details}</td>
                            <td>{h.staff_name}</td>
                            <td>{fmtDT(h.created_at)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </>
          ) : !error ? (
            <p className="queue-empty">Loading equipment details&hellip;</p>
          ) : null}
        </div>
        <div className="detail-modal-footer">
          <button type="button" className="queue-refresh-btn" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  )
}
