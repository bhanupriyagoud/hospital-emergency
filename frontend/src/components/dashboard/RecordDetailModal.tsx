import { useEffect, useRef, useState } from 'react'
import { AlertBanner } from '../AlertBanner.tsx'
import {
  CloseIcon,
  DownloadIcon,
  EyeIcon,
  FileTextIcon,
  UploadIcon,
} from '../Icons.tsx'
import { ApiError } from '../../services/api.ts'
import {
  DOCUMENT_CATEGORY_OPTIONS,
  fetchDocumentBlob,
  fetchEncounterDocuments,
  fetchPatientDocuments,
  formatFileSize,
  uploadEncounterDocument,
  validateClientDocument,
} from '../../services/documentService.ts'
import {
  fetchEncounterById,
  updateEncounterVersioned,
} from '../../services/patientService.ts'
import {
  canAllocateBundles,
  fetchResourceBundles,
  formatBundleStatusLabel,
} from '../../services/resourceBundleService.ts'
import type {
  DocumentCategory,
  EncounterResponse,
  HospitalRole,
  PatientDocumentResponse,
  PriorityLevel,
  ResourceBundleResponse,
  SearchResultItem,
} from '../../types/api.ts'

interface RecordDetailModalProps {
  item: SearchResultItem | null
  userRole?: HospitalRole
  onClose: () => void
  onAllocateBundle?: (encounter: EncounterResponse) => void
}

const DOCUMENT_ALLOWED_ROLES = new Set<HospitalRole>([
  'administrator',
  'emergency_coordinator',
  'physician',
  'triage_nurse',
])

function formatDateTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  return date.toLocaleString()
}

export function RecordDetailModal({
  item,
  userRole,
  onClose,
  onAllocateBundle,
}: RecordDetailModalProps) {
  const [liveEncounter, setLiveEncounter] = useState<EncounterResponse | null>(
    null,
  )
  const [encounterBundles, setEncounterBundles] = useState<ResourceBundleResponse[]>([])
  const [error, setError] = useState<string | null>(null)

  const [documents, setDocuments] = useState<PatientDocumentResponse[]>([])
  const [docsLoadedForKey, setDocsLoadedForKey] = useState<string | null>(null)
  const [docsError, setDocsError] = useState<string | null>(null)
  const [docActionBusyId, setDocActionBusyId] = useState<string | null>(null)
  const [uploadCategory, setUploadCategory] = useState<DocumentCategory>('other')
  const [uploading, setUploading] = useState(false)
  const [uploadProgress, setUploadProgress] = useState(0)
  const [uploadNotice, setUploadNotice] = useState<string | null>(null)
  const fileInputRef = useRef<HTMLInputElement | null>(null)

  const [editPriority, setEditPriority] = useState<PriorityLevel | ''>('')
  const [priorityReason, setPriorityReason] = useState('')
  const [editComplaint, setEditComplaint] = useState<string | null>(null)
  const [savingEncounter, setSavingEncounter] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)
  const [saveNotice, setSaveNotice] = useState<string | null>(null)

  const canAccessDocuments =
    userRole === undefined ? false : DOCUMENT_ALLOWED_ROLES.has(userRole)
  const itemDocKey = item ? `${item.type}:${item.id}` : null
  const docsLoading =
    canAccessDocuments &&
    item !== null &&
    (item.type === 'encounter' || item.type === 'patient') &&
    docsLoadedForKey !== itemDocKey

  useEffect(() => {
    if (!item || item.type !== 'encounter') {
      return
    }
    const controller = new AbortController()
    Promise.all([
      fetchEncounterById(item.id, controller.signal),
      fetchResourceBundles({ encounter_id: item.id }, controller.signal).catch(() => []),
    ])
      .then(([data, bundleRows]) => {
        setError(null)
        setLiveEncounter(data)
        setEncounterBundles(Array.isArray(bundleRows) ? bundleRows : [])
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401) return
        setError(
          err instanceof ApiError
            ? err.message
            : 'Unable to refresh encounter details.',
        )
      })

    return () => {
      controller.abort()
    }
  }, [item])

  useEffect(() => {
    if (!item || !canAccessDocuments) return
    if (item.type !== 'encounter' && item.type !== 'patient') return

    const controller = new AbortController()
    const key = `${item.type}:${item.id}`

    const request =
      item.type === 'encounter'
        ? fetchEncounterDocuments(item.id, controller.signal)
        : fetchPatientDocuments(item.id, controller.signal)

    request
      .then((rows) => {
        setDocsError(null)
        setUploadNotice(null)
        setDocuments(rows)
      })
      .catch((err: unknown) => {
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (err instanceof ApiError && err.status === 401) return
        setDocuments([])
        setDocsError(
          err instanceof ApiError
            ? err.message
            : 'Unable to load medical documents.',
        )
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setDocsLoadedForKey(key)
        }
      })

    return () => controller.abort()
  }, [item, canAccessDocuments])

  useEffect(() => {
    if (!item) return
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [item, onClose])

  if (!item) return null

  const enc =
    item.type === 'encounter' && liveEncounter?.id === item.id
      ? liveEncounter
      : null
  const loading = item.type === 'encounter' && enc === null && error === null

  const handleOpenDocument = async (
    doc: PatientDocumentResponse,
    disposition: 'inline' | 'attachment',
  ) => {
    setDocActionBusyId(doc.id)
    setDocsError(null)
    try {
      const blob = await fetchDocumentBlob(doc.id, disposition)
      const blobUrl = URL.createObjectURL(blob)
      if (disposition === 'inline') {
        window.open(blobUrl, '_blank', 'noopener,noreferrer')
        window.setTimeout(() => URL.revokeObjectURL(blobUrl), 60_000)
      } else {
        const link = document.createElement('a')
        link.href = blobUrl
        link.download = doc.original_filename
        document.body.appendChild(link)
        link.click()
        link.remove()
        window.setTimeout(() => URL.revokeObjectURL(blobUrl), 5_000)
      }
    } catch (err) {
      setDocsError(
        err instanceof ApiError
          ? err.message
          : 'Unable to open the selected document.',
      )
    } finally {
      setDocActionBusyId(null)
    }
  }

  const handleAttachNewDocument = async (file: File | undefined) => {
    if (!file || item.type !== 'encounter' || uploading) return
    const clientError = validateClientDocument(file)
    if (clientError) {
      setDocsError(clientError)
      return
    }
    setUploading(true)
    setUploadProgress(0)
    setDocsError(null)
    setUploadNotice(null)
    try {
      const uploaded = await uploadEncounterDocument(
        item.id,
        file,
        uploadCategory,
        setUploadProgress,
      )
      setDocuments((prev) => [uploaded, ...prev])
      setUploadNotice(`Uploaded "${uploaded.original_filename}".`)
    } catch (err) {
      setDocsError(
        err instanceof ApiError ? err.message : 'Document upload failed.',
      )
    } finally {
      setUploading(false)
    }
  }

  const handleSaveEncounterUpdate = async () => {
    if (!enc || savingEncounter) return
    const nextPriority = editPriority || enc.triage_priority
    const priorityChanged = nextPriority !== enc.triage_priority
    if (priorityChanged && !priorityReason.trim()) {
      setSaveError('Please enter a reason for changing the triage priority.')
      return
    }
    if (
      priorityChanged &&
      !window.confirm(
        `Change triage priority for ${enc.encounter_code} from ${enc.triage_priority} to ${nextPriority}?`,
      )
    ) {
      return
    }

    setSavingEncounter(true)
    setSaveError(null)
    setSaveNotice(null)
    try {
      const updated = await updateEncounterVersioned(enc.id, {
        version: enc.version ?? 1,
        triage_priority: priorityChanged ? nextPriority : undefined,
        priority_reason: priorityChanged ? priorityReason.trim() : undefined,
        chief_complaint: editComplaint !== null ? editComplaint : undefined,
      })
      setLiveEncounter(updated)
      setEditPriority('')
      setPriorityReason('')
      setEditComplaint(null)
      setSaveNotice(`Saved changes (now version v${updated.version ?? 1}).`)
    } catch (err) {
      if (err instanceof ApiError && err.status === 409) {
        setSaveError(
          'Conflict (HTTP 409): Another staff member updated this case first. Latest encounter data has been refreshed.',
        )
        try {
          const fresh = await fetchEncounterById(enc.id)
          setLiveEncounter(fresh)
          setEditPriority('')
          setPriorityReason('')
          setEditComplaint(null)
        } catch {
          // Keep conflict banner visible if refresh fails.
        }
      } else {
        setSaveError(
          err instanceof ApiError ? err.message : 'Unable to update encounter.',
        )
      }
    } finally {
      setSavingEncounter(false)
    }
  }

  return (
    <div
      className="detail-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="detail-modal-title"
      onClick={onClose}
    >
      <div className="detail-modal eq-modal-wide" onClick={(e) => e.stopPropagation()}>
        <header className="detail-modal-header">
          <div>
            <span className={`search-type-badge search-type-badge--${item.type}`}>
              {item.type}
            </span>
            <h2 id="detail-modal-title" className="detail-modal-title">
              {enc ? enc.patient_name : item.title}
            </h2>
            <p className="detail-modal-code">
              {enc ? `${enc.encounter_code} · ${enc.patient_code}` : item.primary_code}
              {!enc && item.secondary_code ? ` · ${item.secondary_code}` : ''}
            </p>
          </div>
          <button
            type="button"
            className="detail-modal-close"
            onClick={onClose}
            aria-label="Close record details"
          >
            <CloseIcon size={18} />
          </button>
        </header>

        <div className="detail-modal-body">
          {loading ? (
            <p className="queue-empty">Loading record details&hellip;</p>
          ) : null}

          {error ? (
            <AlertBanner variant="error" title="Refresh error" message={error} />
          ) : null}

          <dl className="detail-grid">
            <div>
              <dt>{item.type === 'case' ? 'Zone' : 'Department'}</dt>
              <dd>{enc ? enc.department : item.department_or_zone}</dd>
            </div>

            {enc?.triage_priority || item.priority ? (
              <div>
                <dt>Triage Priority</dt>
                <dd>
                  <span
                    className={`queue-priority queue-priority--${enc?.triage_priority ?? item.priority}`}
                  >
                    {enc?.triage_priority ?? item.priority}
                  </span>
                </dd>
              </div>
            ) : null}

            {enc?.status_label || item.status ? (
              <div>
                <dt>Status</dt>
                <dd>{enc ? enc.status_label : item.status}</dd>
              </div>
            ) : null}

            <div>
              <dt>{item.type === 'patient' ? 'Registered At' : 'Arrival Time'}</dt>
              <dd>{formatDateTime(enc ? enc.arrived_at : item.timestamp)}</dd>
            </div>

            {item.age !== null ? (
              <div>
                <dt>Age / Gender</dt>
                <dd style={{ textTransform: 'capitalize' }}>
                  {enc ? enc.age : item.age} yrs &middot;{' '}
                  {(enc ? enc.gender : item.gender ?? '').replace(/_/g, ' ')}
                </dd>
              </div>
            ) : null}

            {item.contact_number ? (
              <div>
                <dt>Contact Number</dt>
                <dd>{item.contact_number}</dd>
              </div>
            ) : null}

            {item.address ? (
              <div className="detail-field--full">
                <dt>Address</dt>
                <dd>{item.address}</dd>
              </div>
            ) : null}

            {enc?.chief_complaint || item.chief_complaint ? (
              <div className="detail-field--full">
                <dt>Chief Complaint</dt>
                <dd>{enc?.chief_complaint ?? item.chief_complaint}</dd>
              </div>
            ) : null}

            {enc ? (
              <div>
                <dt>Record Version</dt>
                <dd>v{enc.version ?? 1}</dd>
              </div>
            ) : null}
            {enc && encounterBundles[0] ? (
              <div>
                <dt>Resource Bundle</dt>
                <dd>
                  <span
                    className={`bundle-status-pill bundle-status-pill--${encounterBundles[0].status}`}
                  >
                    {formatBundleStatusLabel(encounterBundles[0].status)} &middot;{' '}
                    {encounterBundles[0].bundle_code}
                  </span>
                </dd>
              </div>
            ) : null}
          </dl>

          {enc && onAllocateBundle && canAllocateBundles(userRole) ? (
            <div style={{ marginTop: '0.75rem', display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="staff-act-btn staff-act-btn--approve"
                onClick={() => onAllocateBundle(enc)}
              >
                {encounterBundles.some((b) => b.status === 'held')
                  ? 'Manage Resource Bundle Hold'
                  : 'Allocate Resource Bundle'}
              </button>
            </div>
          ) : null}

          {enc && canAccessDocuments ? (
            <section className="detail-docs-section" aria-labelledby="priority-update-heading">
              <div className="detail-docs-header">
                <h3 id="priority-update-heading" className="detail-docs-title">
                  Priority &amp; Case Update (Version v{enc.version ?? 1})
                </h3>
              </div>

              {saveError ? (
                <AlertBanner variant="error" title="Update rejected" message={saveError} />
              ) : null}
              {saveNotice ? (
                <AlertBanner variant="notice" title="Encounter updated" message={saveNotice} />
              ) : null}

              <div className="intake-grid" style={{ marginTop: '0.6rem' }}>
                <div className="form-field">
                  <label htmlFor="modal-priority-select" className="form-label">
                    Triage Priority
                  </label>
                  <select
                    id="modal-priority-select"
                    className="form-select"
                    value={editPriority || enc.triage_priority}
                    disabled={savingEncounter}
                    onChange={(e) => setEditPriority(e.target.value as PriorityLevel)}
                  >
                    <option value="P1">P1 &mdash; Immediate</option>
                    <option value="P2">P2 &mdash; Emergent</option>
                    <option value="P3">P3 &mdash; Urgent</option>
                    <option value="P4">P4 &mdash; Less Urgent</option>
                  </select>
                </div>

                <div className="form-field">
                  <label htmlFor="modal-priority-reason" className="form-label">
                    Reason for Priority Change (Required if changed)
                  </label>
                  <input
                    id="modal-priority-reason"
                    type="text"
                    className="form-input"
                    placeholder="e.g. Clinical reassessment"
                    value={priorityReason}
                    disabled={savingEncounter}
                    onChange={(e) => setPriorityReason(e.target.value)}
                  />
                </div>

                <div className="form-field intake-field--span2">
                  <label htmlFor="modal-chief-complaint" className="form-label">
                    Chief Complaint
                  </label>
                  <input
                    id="modal-chief-complaint"
                    type="text"
                    className="form-input"
                    value={editComplaint ?? enc.chief_complaint ?? ''}
                    disabled={savingEncounter}
                    onChange={(e) => setEditComplaint(e.target.value)}
                  />
                </div>
              </div>

              <div style={{ marginTop: '0.65rem', display: 'flex', justifyContent: 'flex-end' }}>
                <button
                  type="button"
                  className="btn-primary bed-action-btn"
                  disabled={savingEncounter}
                  onClick={() => void handleSaveEncounterUpdate()}
                >
                  {savingEncounter ? 'Saving...' : 'Save Update'}
                </button>
              </div>
            </section>
          ) : null}

          {item.type === 'encounter' || item.type === 'patient' ? (
            <section className="detail-docs-section" aria-labelledby="detail-docs-heading">
              <div className="detail-docs-header">
                <h3 id="detail-docs-heading" className="detail-docs-title">
                  Medical Documents
                </h3>

                {canAccessDocuments && item.type === 'encounter' ? (
                  <div className="detail-docs-actions">
                    <select
                      aria-label="Category for new document"
                      className="doc-category-select"
                      value={uploadCategory}
                      disabled={uploading}
                      onChange={(e) => setUploadCategory(e.target.value as DocumentCategory)}
                    >
                      {DOCUMENT_CATEGORY_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
                      style={{ display: 'none' }}
                      onChange={(e) => {
                        void handleAttachNewDocument(e.target.files?.[0])
                        e.target.value = ''
                      }}
                    />
                    <button
                      type="button"
                      className="detail-doc-btn"
                      disabled={uploading}
                      onClick={() => fileInputRef.current?.click()}
                    >
                      <UploadIcon size={14} />
                      {uploading ? `Uploading ${uploadProgress}%` : 'Upload Document'}
                    </button>
                  </div>
                ) : null}
              </div>

              {!canAccessDocuments ? (
                <p className="form-hint">
                  You don&apos;t have permission to access medical documents.
                </p>
              ) : (
                <>
                  {uploadNotice ? (
                    <AlertBanner variant="notice" title="Document uploaded" message={uploadNotice} />
                  ) : null}
                  {docsError ? (
                    <AlertBanner variant="error" title="Document access error" message={docsError} />
                  ) : null}

                  {docsLoading ? (
                    <p className="queue-empty">Loading medical documents&hellip;</p>
                  ) : documents.length === 0 ? (
                    <p className="queue-empty">No medical documents attached yet.</p>
                  ) : (
                    <ul className="doc-file-list">
                      {documents.map((doc) => (
                        <li key={doc.id} className="doc-file-row">
                          <span className="doc-file-icon">
                            <FileTextIcon size={18} />
                          </span>
                          <div className="doc-file-main">
                            <div className="doc-file-top">
                              <span className="doc-file-name" title={doc.original_filename}>
                                {doc.original_filename}
                              </span>
                              <span className="doc-format-badge">
                                {doc.file_extension.toUpperCase()}
                              </span>
                              <span className="doc-file-size">
                                {formatFileSize(doc.file_size_bytes)}
                              </span>
                            </div>
                            <p className="doc-dropzone-sub" style={{ marginTop: 0 }}>
                              {doc.category_label} &middot; {doc.uploaded_by_name} &middot;{' '}
                              {formatDateTime(doc.uploaded_at)}
                            </p>
                          </div>
                          <div className="detail-docs-actions">
                            <button
                              type="button"
                              className="detail-doc-btn"
                              disabled={docActionBusyId === doc.id}
                              onClick={() => void handleOpenDocument(doc, 'inline')}
                            >
                              <EyeIcon size={14} />
                              View
                            </button>
                            <button
                              type="button"
                              className="detail-doc-btn"
                              disabled={docActionBusyId === doc.id}
                              onClick={() => void handleOpenDocument(doc, 'attachment')}
                            >
                              <DownloadIcon size={14} />
                              Download
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </>
              )}
            </section>
          ) : null}
        </div>

        <footer className="detail-modal-footer">
          <button
            type="button"
            className="queue-refresh-btn"
            onClick={onClose}
          >
            Close
          </button>
        </footer>
      </div>
    </div>
  )
}
