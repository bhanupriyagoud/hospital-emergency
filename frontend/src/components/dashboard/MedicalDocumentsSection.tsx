import { useRef, useState } from 'react'
import type { ChangeEvent, DragEvent } from 'react'
import { FileTextIcon, TrashIcon, UploadIcon } from '../Icons.tsx'
import {
  DOCUMENT_CATEGORY_OPTIONS,
  formatFileSize,
  validateClientDocument,
} from '../../services/documentService.ts'
import type { DocumentCategory } from '../../types/api.ts'

export interface QueuedDocumentItem {
  id: string
  file: File
  category: DocumentCategory
  status: 'ready' | 'uploading' | 'uploaded' | 'error'
  progress: number
  error?: string
}

interface MedicalDocumentsSectionProps {
  items: readonly QueuedDocumentItem[]
  disabled?: boolean
  onAddFiles: (files: File[]) => void
  onUpdateCategory: (id: string, category: DocumentCategory) => void
  onRemoveItem: (id: string) => void
}

export function MedicalDocumentsSection({
  items,
  disabled = false,
  onAddFiles,
  onUpdateCategory,
  onRemoveItem,
}: MedicalDocumentsSectionProps) {
  const inputRef = useRef<HTMLInputElement | null>(null)
  const [dragging, setDragging] = useState(false)
  const [selectionError, setSelectionError] = useState<string | null>(null)

  const handleIncoming = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return
    const valid: File[] = []
    const rejected: string[] = []
    Array.from(fileList).forEach((file) => {
      const err = validateClientDocument(file)
      if (err) {
        rejected.push(`${file.name}: ${err}`)
      } else {
        valid.push(file)
      }
    })
    setSelectionError(rejected.length > 0 ? rejected.join(' ') : null)
    if (valid.length > 0) {
      onAddFiles(valid)
    }
  }

  const handleChange = (e: ChangeEvent<HTMLInputElement>) => {
    handleIncoming(e.target.files)
    e.target.value = ''
  }

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault()
    setDragging(false)
    if (disabled) return
    handleIncoming(e.dataTransfer.files)
  }

  return (
    <fieldset className="intake-section">
      <legend className="intake-section-title">
        5. Medical Documents (Optional)
      </legend>

      <div
        className={`doc-dropzone${dragging ? ' doc-dropzone--active' : ''}${disabled ? ' doc-dropzone--disabled' : ''}`}
        onDragOver={(e) => {
          e.preventDefault()
          if (!disabled) setDragging(true)
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        onClick={() => {
          if (!disabled) inputRef.current?.click()
        }}
        role="button"
        tabIndex={disabled ? -1 : 0}
        aria-label="Upload medical documents"
        onKeyDown={(e) => {
          if (!disabled && (e.key === 'Enter' || e.key === ' ')) {
            e.preventDefault()
            inputRef.current?.click()
          }
        }}
      >
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
          style={{ display: 'none' }}
          disabled={disabled}
          onChange={handleChange}
        />
        <span className="doc-dropzone-icon">
          <UploadIcon size={22} />
        </span>
        <div>
          <p className="doc-dropzone-title">
            Click to choose files or drag and drop medical records here
          </p>
          <p className="doc-dropzone-sub">
            Supports PDF, JPG, JPEG, and PNG (up to 10 MB per file). Optional — you can register the patient without uploading documents.
          </p>
        </div>
      </div>

      {selectionError ? <p className="form-error" style={{ marginTop: '0.5rem' }}>{selectionError}</p> : null}

      {items.length > 0 ? (
        <ul className="doc-file-list" aria-label="Selected medical documents">
          {items.map((item) => {
            const ext = item.file.name.split('.').pop()?.toUpperCase() ?? 'FILE'
            return (
              <li key={item.id} className={`doc-file-row doc-file-row--${item.status}`}>
                <span className="doc-file-icon">
                  <FileTextIcon size={18} />
                </span>
                <div className="doc-file-main">
                  <div className="doc-file-top">
                    <span className="doc-file-name" title={item.file.name}>
                      {item.file.name}
                    </span>
                    <span className="doc-format-badge">{ext}</span>
                    <span className="doc-file-size">{formatFileSize(item.file.size)}</span>
                  </div>

                  <div className="doc-file-meta">
                    <select
                      aria-label={`Document type for ${item.file.name}`}
                      className="doc-category-select"
                      value={item.category}
                      disabled={disabled || item.status === 'uploading' || item.status === 'uploaded'}
                      onChange={(e) =>
                        onUpdateCategory(item.id, e.target.value as DocumentCategory)
                      }
                    >
                      {DOCUMENT_CATEGORY_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>

                    <span className={`doc-status-pill doc-status-pill--${item.status}`}>
                      {item.status === 'ready'
                        ? 'Ready to upload'
                        : item.status === 'uploading'
                          ? `Uploading ${item.progress}%`
                          : item.status === 'uploaded'
                            ? 'Uploaded'
                            : 'Failed'}
                    </span>
                  </div>

                  {item.status === 'uploading' || item.status === 'uploaded' ? (
                    <div className="doc-progress-track" aria-hidden="true">
                      <div
                        className={`doc-progress-fill${item.status === 'uploaded' ? ' doc-progress-fill--done' : ''}`}
                        style={{ width: `${item.progress}%` }}
                      />
                    </div>
                  ) : null}

                  {item.error ? <p className="doc-file-error">{item.error}</p> : null}
                </div>

                {item.status === 'ready' || item.status === 'error' ? (
                  <button
                    type="button"
                    className="doc-remove-btn"
                    onClick={() => onRemoveItem(item.id)}
                    aria-label={`Remove ${item.file.name}`}
                    disabled={disabled}
                  >
                    <TrashIcon size={15} />
                  </button>
                ) : null}
              </li>
            )
          })}
        </ul>
      ) : null}
    </fieldset>
  )
}
