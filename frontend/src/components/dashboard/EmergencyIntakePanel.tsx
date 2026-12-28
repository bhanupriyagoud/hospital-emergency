import { useState } from 'react'
import type { FormEvent } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import { CheckCircleIcon } from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import { markBedNotRequired } from '../../services/bedService.ts'
import {
  assignEquipmentDevice,
  fetchEquipmentDevices,
} from '../../services/equipmentService.ts'
import { uploadEncounterDocument } from '../../services/documentService.ts'
import { registerPatientEncounter } from '../../services/patientService.ts'
import { canAllocateBundles } from '../../services/resourceBundleService.ts'
import type {
  CaseStatus,
  DocumentCategory,
  EncounterResponse,
  EquipmentDeviceResponse,
  Gender,
  HospitalRole,
  PatientEncounterCreateResponse,
  PriorityLevel,
} from '../../types/api.ts'
import {
  MedicalDocumentsSection,
  type QueuedDocumentItem,
} from './MedicalDocumentsSection.tsx'

interface EmergencyIntakePanelProps {
  departmentOptions: readonly string[]
  userRole?: HospitalRole
  onRegistered: (result: PatientEncounterCreateResponse) => void
  onRequestBed: (encounter: EncounterResponse) => void
  onAllocateBundle?: (encounter: EncounterResponse) => void
}

const DEFAULT_DEPARTMENTS = [
  'Emergency Dept (ED)',
  'Intensive Care (ICU)',
  'Trauma Unit',
  'Cardiac Care (CCU)',
  'Pediatric Emergency',
  'General Acute Observation',
] as const

const MOBILE_10_DIGITS = /^[0-9]{10}$/

interface IntakeErrors {
  fullName?: string
  age?: string
  gender?: string
  contactNumber?: string
  address?: string
  department?: string
  triagePriority?: string
}

export function EmergencyIntakePanel({
  departmentOptions,
  userRole,
  onRegistered,
  onRequestBed,
  onAllocateBundle,
}: EmergencyIntakePanelProps) {
  const [fullName, setFullName] = useState('')
  const [age, setAge] = useState('')
  const [gender, setGender] = useState<Gender | ''>('')
  const [contactNumber, setContactNumber] = useState('')
  const [address, setAddress] = useState('')
  const [department, setDepartment] = useState('')
  const [bedCategory, setBedCategory] = useState('')
  const [requiredEquipment, setRequiredEquipment] = useState('')
  const [triagePriority, setTriagePriority] = useState<PriorityLevel | ''>('')
  const [status, setStatus] = useState<CaseStatus>('triaged')
  const [chiefComplaint, setChiefComplaint] = useState('')

  const [errors, setErrors] = useState<IntakeErrors>({})
  const [submitting, setSubmitting] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)
  const [confirmation, setConfirmation] =
    useState<PatientEncounterCreateResponse | null>(null)
  const [decisionBusy, setDecisionBusy] = useState(false)
  const [decisionMessage, setDecisionMessage] = useState<string | null>(null)
  const [matchingDevices, setMatchingDevices] = useState<EquipmentDeviceResponse[]>([])
  const [equipNotice, setEquipNotice] = useState<string | null>(null)
  const [queuedDocs, setQueuedDocs] = useState<QueuedDocumentItem[]>([])
  const [uploadedDocResults, setUploadedDocResults] = useState<QueuedDocumentItem[]>([])

  const mergedDepartments = Array.from(
    new Set([...departmentOptions, ...DEFAULT_DEPARTMENTS]),
  )

  const validate = (): IntakeErrors => {
    const next: IntakeErrors = {}
    if (fullName.trim().length < 2) {
      next.fullName = 'Please enter the patient’s full name (at least 2 characters).'
    }
    const parsedAge = Number(age)
    if (
      !age.trim() ||
      !Number.isInteger(parsedAge) ||
      parsedAge < 0 ||
      parsedAge > 130
    ) {
      next.age = 'Please enter a valid age between 0 and 130.'
    }
    if (!gender) {
      next.gender = 'Please select the patient’s gender.'
    }
    if (!MOBILE_10_DIGITS.test(contactNumber)) {
      next.contactNumber =
        contactNumber.length === 0
          ? 'Mobile number is required (10 digits).'
          : `Enter exactly 10 digits (${contactNumber.length}/10 entered).`
    }
    if (address.trim().length < 4) {
      next.address = 'Please enter the patient’s residential address.'
    }
    if (!department.trim()) {
      next.department = 'Please select a receiving department.'
    }
    if (!triagePriority) {
      next.triagePriority =
        'Authorized staff must select a triage priority level.'
    }
    return next
  }

  const handleMobileChange = (rawValue: string) => {
    // Allow numeric characters only and prevent entering more than 10 digits.
    const digitsOnly = rawValue.replace(/\D/g, '').slice(0, 10)
    setContactNumber(digitsOnly)
    if (errors.contactNumber) {
      setErrors((prev) => ({
        ...prev,
        contactNumber:
          digitsOnly.length === 10
            ? undefined
            : `Enter exactly 10 digits (${digitsOnly.length}/10 entered).`,
      }))
    }
  }

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (submitting) return

    const nextErrors = validate()
    setErrors(nextErrors)
    if (Object.keys(nextErrors).length > 0) {
      setConfirmation(null)
      return
    }

    setSubmitting(true)
    setSubmitError(null)
    setConfirmation(null)

    try {
      const result = await registerPatientEncounter({
        full_name: fullName.trim(),
        age: Number(age),
        gender: gender as Gender,
        contact_number: contactNumber,
        address: address.trim(),
        department: department.trim(),
        required_bed_category: bedCategory.trim() || undefined,
        required_equipment: requiredEquipment.trim() || undefined,
        triage_priority: triagePriority as PriorityLevel,
        status,
        chief_complaint: chiefComplaint.trim() || undefined,
      })

      setConfirmation(result)
      setDecisionMessage(null)
      setEquipNotice(null)
      setMatchingDevices([])

      // Upload optional medical documents independently after patient & encounter save.
      // Any document error is isolated so the saved patient registration remains intact.
      if (queuedDocs.length > 0) {
        const pendingSnapshot: QueuedDocumentItem[] = queuedDocs.map((d) => ({
          ...d,
          status: 'uploading',
          progress: 0,
          error: undefined,
        }))
        setUploadedDocResults(pendingSnapshot)
        setQueuedDocs([])

        for (const docItem of pendingSnapshot) {
          try {
            await uploadEncounterDocument(
              result.encounter.id,
              docItem.file,
              docItem.category,
              (percent) => {
                setUploadedDocResults((prev) =>
                  prev.map((row) =>
                    row.id === docItem.id ? { ...row, progress: percent } : row,
                  ),
                )
              },
            )
            setUploadedDocResults((prev) =>
              prev.map((row) =>
                row.id === docItem.id
                  ? { ...row, status: 'uploaded', progress: 100 }
                  : row,
              ),
            )
          } catch (uploadErr) {
            setUploadedDocResults((prev) =>
              prev.map((row) =>
                row.id === docItem.id
                  ? {
                      ...row,
                      status: 'error',
                      error:
                        uploadErr instanceof ApiError
                          ? uploadErr.message
                          : 'Upload failed. You can retry from patient details.',
                    }
                  : row,
              ),
            )
          }
        }
      } else {
        setUploadedDocResults([])
      }

      if (requiredEquipment.trim()) {
        try {
          const matches = await fetchEquipmentDevices({
            category: requiredEquipment.trim(),
            status: 'available',
          })
          setMatchingDevices(matches)
        } catch {
          setMatchingDevices([])
        }
      }
      setFullName('')
      setAge('')
      setGender('')
      setContactNumber('')
      setAddress('')
      setDepartment('')
      setBedCategory('')
      setRequiredEquipment('')
      setTriagePriority('')
      setStatus('triaged')
      setChiefComplaint('')
      setErrors({})
      onRegistered(result)
    } catch (error) {
      setSubmitError(
        error instanceof ApiError
          ? error.message
          : 'Unable to save patient registration. Please try again.',
      )
    } finally {
      setSubmitting(false)
    }
  }

  const handleNoBed = async () => {
    if (!confirmation || decisionBusy) return
    setDecisionBusy(true)
    setSubmitError(null)
    try {
      const res = await markBedNotRequired(confirmation.encounter.id)
      setDecisionMessage(res.message)
      setConfirmation((prev) =>
        prev
          ? {
              ...prev,
              encounter: {
                ...prev.encounter,
                bed_requirement: res.bed_requirement,
                bed_requirement_label: 'Not Required',
                bed_allocation_status: res.bed_allocation_status,
                bed_allocation_status_label: 'Not Required',
              },
            }
          : null,
      )
      onRegistered(confirmation)
    } catch (error) {
      setSubmitError(
        error instanceof ApiError
          ? error.message
          : 'Could not update bed requirement.',
      )
    } finally {
      setDecisionBusy(false)
    }
  }

  return (
    <section className="dash-panel" aria-labelledby="intake-panel-title">
      <header className="dash-panel-header">
        <div>
          <h2 id="intake-panel-title" className="dash-panel-title">
            Emergency Patient Registration
          </h2>
          <p className="dash-panel-sub">
            Complete the sections below to register a patient and assign their
            emergency visit.
          </p>
        </div>
      </header>

      <form className="intake-form" onSubmit={handleSubmit} noValidate>
        {submitError ? (
          <AlertBanner
            variant="error"
            title="Could not register patient"
            message={submitError}
          />
        ) : null}

        {confirmation ? (
          <div className="intake-confirmation" role="status" aria-live="polite">
            <div className="intake-confirmation-head">
              <CheckCircleIcon size={20} className="intake-confirmation-icon" />
              <div>
                <h3 className="intake-confirmation-title">
                  Registration Confirmation
                </h3>
                <p className="intake-confirmation-sub">
                  The patient and emergency visit have been saved and added to
                  the queue.
                </p>
              </div>
            </div>
            <dl className="intake-confirmation-grid">
              <div>
                <dt>Patient ID</dt>
                <dd>{confirmation.patient.patient_code}</dd>
              </div>
              <div>
                <dt>Patient Name</dt>
                <dd>{confirmation.patient.full_name}</dd>
              </div>
              <div>
                <dt>Encounter ID</dt>
                <dd>{confirmation.encounter.encounter_code}</dd>
              </div>
              <div>
                <dt>Department</dt>
                <dd>{confirmation.encounter.department}</dd>
              </div>
              <div>
                <dt>Triage Priority</dt>
                <dd>
                  <span
                    className={`queue-priority queue-priority--${confirmation.encounter.triage_priority}`}
                  >
                    {confirmation.encounter.triage_priority}
                  </span>
                </dd>
              </div>
              <div>
                <dt>Mobile Number</dt>
                <dd>{confirmation.patient.contact_number}</dd>
              </div>
            </dl>

            <div className="bed-decision-box">
              {decisionMessage ? (
                <p className="bed-decision-done">{decisionMessage}</p>
              ) : (
                <>
                  <p className="bed-decision-prompt">
                    <strong>Does this patient require a hospital bed?</strong>{' '}
                    Registration is already saved — bed allocation is a separate
                    step.
                  </p>
                  <div className="bed-hold-actions">
                    <button
                      type="button"
                      className="btn-primary bed-action-btn"
                      disabled={decisionBusy}
                      onClick={() => onRequestBed(confirmation.encounter)}
                    >
                      Yes, request a bed
                    </button>
                    {onAllocateBundle && canAllocateBundles(userRole) ? (
                      <button
                        type="button"
                        className="queue-refresh-btn"
                        disabled={decisionBusy}
                        onClick={() => onAllocateBundle(confirmation.encounter)}
                      >
                        Allocate Resource Bundle
                      </button>
                    ) : null}
                    <button
                      type="button"
                      className="queue-refresh-btn"
                      disabled={decisionBusy}
                      onClick={() => void handleNoBed()}
                    >
                      {decisionBusy
                        ? 'Updating...'
                        : 'No, continue without bed allocation'}
                    </button>
                  </div>
                </>
              )}
            </div>

            {uploadedDocResults.length > 0 ? (
              <div className="bed-decision-box" style={{ marginTop: '0.65rem' }}>
                <p className="bed-decision-prompt">
                  <strong>Medical Documents Upload Status</strong> ({uploadedDocResults.filter((d) => d.status === 'uploaded').length}/{uploadedDocResults.length} uploaded)
                </p>
                <ul className="doc-file-list" style={{ marginTop: '0.45rem' }}>
                  {uploadedDocResults.map((doc) => (
                    <li key={doc.id} className={`doc-file-row doc-file-row--${doc.status}`}>
                      <div className="doc-file-main">
                        <div className="doc-file-top">
                          <span className="doc-file-name">{doc.file.name}</span>
                          <span className={`doc-status-pill doc-status-pill--${doc.status}`}>
                            {doc.status === 'uploading'
                              ? `Uploading ${doc.progress}%`
                              : doc.status === 'uploaded'
                                ? 'Uploaded'
                                : 'Failed'}
                          </span>
                        </div>
                        {doc.status === 'uploading' || doc.status === 'uploaded' ? (
                          <div className="doc-progress-track">
                            <div
                              className={`doc-progress-fill${doc.status === 'uploaded' ? ' doc-progress-fill--done' : ''}`}
                              style={{ width: `${doc.progress}%` }}
                            />
                          </div>
                        ) : null}
                        {doc.error ? <p className="doc-file-error">{doc.error}</p> : null}
                      </div>
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}

            {confirmation.encounter.required_equipment ? (
              <div className="bed-decision-box" style={{ marginTop: '0.65rem' }}>
                <p className="bed-decision-prompt">
                  <strong>Requested Equipment:</strong> {confirmation.encounter.required_equipment}
                </p>
                {equipNotice ? (
                  <p className="bed-decision-done">{equipNotice}</p>
                ) : matchingDevices.length === 0 ? (
                  <p className="form-hint">No matching available devices found right now. Manage inventory under Equipment Management.</p>
                ) : (
                  <div className="eq-card-actions">
                    {matchingDevices.slice(0, 4).map((dev) => (
                      <button
                        key={dev.id}
                        type="button"
                        className="eq-card-btn eq-card-btn--primary"
                        disabled={decisionBusy}
                        onClick={async () => {
                          setDecisionBusy(true)
                          try {
                            await assignEquipmentDevice(dev.id, {
                              target_type: 'patient',
                              encounter_id: confirmation.encounter.id,
                              notes: 'Assigned during Emergency Intake.',
                            })
                            setEquipNotice(`Assigned ${dev.equipment_code} (${dev.name}) — status updated to In Use.`)
                            setMatchingDevices((prev) => prev.filter((x) => x.id !== dev.id))
                            onRegistered(confirmation)
                          } catch (err) {
                            setSubmitError(err instanceof ApiError ? err.message : 'Unable to assign equipment.')
                          } finally {
                            setDecisionBusy(false)
                          }
                        }}
                      >
                        Assign {dev.equipment_code} ({dev.location})
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : null}
          </div>
        ) : null}

        {/* Section 1: Patient Information */}
        <fieldset className="intake-section">
          <legend className="intake-section-title">1. Patient Information</legend>
          <div className="intake-grid">
            <div className="form-field">
              <label htmlFor="intake-full-name" className="form-label">
                Full Name
              </label>
              <input
                id="intake-full-name"
                type="text"
                className={`form-input${errors.fullName ? ' form-input--error' : ''}`}
                placeholder="e.g. Rohan Kulkarni"
                value={fullName}
                disabled={submitting}
                onChange={(e) => {
                  setFullName(e.target.value)
                  if (errors.fullName) setErrors((p) => ({ ...p, fullName: undefined }))
                }}
                required
              />
              {errors.fullName ? (
                <p className="form-error">{errors.fullName}</p>
              ) : null}
            </div>

            <div className="form-field">
              <label htmlFor="intake-age" className="form-label">
                Age (Years)
              </label>
              <input
                id="intake-age"
                type="number"
                min={0}
                max={130}
                step={1}
                className={`form-input${errors.age ? ' form-input--error' : ''}`}
                placeholder="e.g. 42"
                value={age}
                disabled={submitting}
                onChange={(e) => {
                  setAge(e.target.value)
                  if (errors.age) setErrors((p) => ({ ...p, age: undefined }))
                }}
                required
              />
              {errors.age ? <p className="form-error">{errors.age}</p> : null}
            </div>

            <div className="form-field">
              <label htmlFor="intake-gender" className="form-label">
                Gender
              </label>
              <select
                id="intake-gender"
                className={`form-select${errors.gender ? ' form-select--error' : ''}`}
                value={gender}
                disabled={submitting}
                onChange={(e) => {
                  setGender(e.target.value as Gender | '')
                  if (errors.gender) setErrors((p) => ({ ...p, gender: undefined }))
                }}
                required
              >
                <option value="">Select gender</option>
                <option value="male">Male</option>
                <option value="female">Female</option>
                <option value="other">Other</option>
                <option value="prefer_not_to_say">Prefer not to say</option>
              </select>
              {errors.gender ? (
                <p className="form-error">{errors.gender}</p>
              ) : null}
            </div>

            <div className="form-field">
              <div className="form-label-row">
                <label htmlFor="intake-contact" className="form-label">
                  Mobile Number (10 digits)
                </label>
                <span className="intake-digit-counter">
                  {contactNumber.length}/10
                </span>
              </div>
              <input
                id="intake-contact"
                type="text"
                inputMode="numeric"
                maxLength={10}
                pattern="[0-9]{10}"
                className={`form-input${errors.contactNumber ? ' form-input--error' : ''}`}
                placeholder="Enter 10-digit mobile number"
                value={contactNumber}
                disabled={submitting}
                onChange={(e) => handleMobileChange(e.target.value)}
                required
              />
              {errors.contactNumber ? (
                <p className="form-error">{errors.contactNumber}</p>
              ) : (
                <p className="form-hint">Numbers only, without country code.</p>
              )}
            </div>

            <div className="form-field intake-field--span2">
              <label htmlFor="intake-address" className="form-label">
                Address
              </label>
              <input
                id="intake-address"
                type="text"
                className={`form-input${errors.address ? ' form-input--error' : ''}`}
                placeholder="Street, area, and city"
                value={address}
                disabled={submitting}
                onChange={(e) => {
                  setAddress(e.target.value)
                  if (errors.address) setErrors((p) => ({ ...p, address: undefined }))
                }}
                required
              />
              {errors.address ? (
                <p className="form-error">{errors.address}</p>
              ) : null}
            </div>
          </div>
        </fieldset>

        {/* Section 2: Emergency Details */}
        <fieldset className="intake-section">
          <legend className="intake-section-title">2. Emergency Details</legend>
          <div className="intake-grid">
            <div className="form-field intake-field--span2">
              <label htmlFor="intake-complaint" className="form-label">
                Reason for Visit / Symptoms (Optional)
              </label>
              <input
                id="intake-complaint"
                type="text"
                className="form-input"
                placeholder="Brief description of symptoms or injury"
                value={chiefComplaint}
                disabled={submitting}
                onChange={(e) => setChiefComplaint(e.target.value)}
              />
            </div>

            <div className="form-field">
              <label htmlFor="intake-status" className="form-label">
                Current Status
              </label>
              <select
                id="intake-status"
                className="form-select"
                value={status}
                disabled={submitting}
                onChange={(e) => setStatus(e.target.value as CaseStatus)}
              >
                <option value="incoming_ems">Arriving by Ambulance</option>
                <option value="triaged">Assessed / Triaged</option>
                <option value="awaiting_bed">Waiting for Bed</option>
                <option value="in_treatment">In Treatment</option>
              </select>
            </div>
          </div>
        </fieldset>

        {/* Section 3 & 4: Department Assignment + Triage Assessment */}
        <div className="intake-two-col">
          <fieldset className="intake-section">
            <legend className="intake-section-title">
              3. Department Assignment
            </legend>
            <div className="form-field">
              <label htmlFor="intake-department" className="form-label">
                Receiving Department
              </label>
              <select
                id="intake-department"
                className={`form-select${errors.department ? ' form-select--error' : ''}`}
                value={department}
                disabled={submitting}
                onChange={(e) => {
                  setDepartment(e.target.value)
                  if (errors.department)
                    setErrors((p) => ({ ...p, department: undefined }))
                }}
                required
              >
                <option value="">Select department</option>
                {mergedDepartments.map((dept) => (
                  <option key={dept} value={dept}>
                    {dept}
                  </option>
                ))}
              </select>
              {errors.department ? (
                <p className="form-error">{errors.department}</p>
              ) : null}
            </div>
            <div className="form-field" style={{ marginTop: '0.65rem' }}>
              <label htmlFor="intake-bed-category" className="form-label">
                Required Bed Category (Optional)
              </label>
              <select
                id="intake-bed-category"
                className="form-select"
                value={bedCategory}
                disabled={submitting}
                onChange={(e) => setBedCategory(e.target.value)}
              >
                <option value="">Any compatible bed</option>
                <option value="Emergency">Emergency</option>
                <option value="Critical Care">Critical Care (ICU)</option>
                <option value="Cardiac">Cardiac (CCU)</option>
                <option value="Standard">Standard / General Ward</option>
              </select>
            </div>
            <div className="form-field" style={{ marginTop: '0.65rem' }}>
              <label htmlFor="intake-equipment" className="form-label">
                Required Equipment (Optional — Clinical Staff Input)
              </label>
              <select
                id="intake-equipment"
                className="form-select"
                value={requiredEquipment}
                disabled={submitting}
                onChange={(e) => setRequiredEquipment(e.target.value)}
              >
                <option value="">None requested at intake</option>
                <option value="Ventilators">Ventilators</option>
                <option value="Patient Monitors">Patient Monitors</option>
                <option value="Oxygen Cylinders">Oxygen Cylinders</option>
                <option value="Infusion Pumps">Infusion Pumps</option>
                <option value="Defibrillators">Defibrillators</option>
                <option value="Suction Machines">Suction Machines</option>
                <option value="ECG Machines">ECG Machines</option>
                <option value="Nebulizers">Nebulizers</option>
                <option value="Wheelchairs">Wheelchairs</option>
                <option value="Stretchers">Stretchers</option>
              </select>
            </div>
          </fieldset>

          <fieldset className="intake-section">
            <legend className="intake-section-title">
              4. Triage Assessment
            </legend>
            <div className="form-field">
              <label htmlFor="intake-priority" className="form-label">
                Triage Priority (Assigned by Staff)
              </label>
              <select
                id="intake-priority"
                className={`form-select${errors.triagePriority ? ' form-select--error' : ''}`}
                value={triagePriority}
                disabled={submitting}
                onChange={(e) => {
                  setTriagePriority(e.target.value as PriorityLevel | '')
                  if (errors.triagePriority)
                    setErrors((p) => ({ ...p, triagePriority: undefined }))
                }}
                required
              >
                <option value="">Select triage priority...</option>
                <option value="P1">P1 &mdash; Immediate (Life-Threatening)</option>
                <option value="P2">P2 &mdash; Emergency (Very Urgent)</option>
                <option value="P3">P3 &mdash; Urgent (Needs Prompt Care)</option>
                <option value="P4">P4 &mdash; Less Urgent (Standard Care)</option>
              </select>
              {errors.triagePriority ? (
                <p className="form-error">{errors.triagePriority}</p>
              ) : (
                <p className="form-hint">
                  Must be selected manually by authorized medical staff.
                </p>
              )}
            </div>
          </fieldset>
        </div>

        <MedicalDocumentsSection
          items={queuedDocs}
          disabled={submitting}
          onAddFiles={(files) => {
            const added: QueuedDocumentItem[] = files.map((file) => ({
              id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
              file,
              category: 'other' as DocumentCategory,
              status: 'ready',
              progress: 0,
            }))
            setQueuedDocs((prev) => [...prev, ...added])
          }}
          onUpdateCategory={(id, category) => {
            setQueuedDocs((prev) =>
              prev.map((item) => (item.id === id ? { ...item, category } : item)),
            )
          }}
          onRemoveItem={(id) => {
            setQueuedDocs((prev) => prev.filter((item) => item.id !== id))
          }}
        />

        <div className="intake-actions">
          <button
            type="submit"
            className="btn-primary intake-submit-btn"
            disabled={submitting}
          >
            {submitting ? 'Registering Patient...' : 'Register Patient'}
          </button>
        </div>
      </form>
    </section>
  )
}
