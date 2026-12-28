import { API_BASE_URL, ApiError, apiRequest } from './api.ts'
import type { DocumentCategory, PatientDocumentResponse } from '../types/api.ts'

export const DOCUMENT_CATEGORY_OPTIONS: ReadonlyArray<{
  value: DocumentCategory
  label: string
}> = [
  { value: 'checkup_report', label: 'Previous Health Checkup Report' },
  { value: 'prescription', label: 'Previous Prescription' },
  { value: 'blood_test', label: 'Blood Test Report' },
  { value: 'xray_scan', label: 'X-Ray / Scan Report' },
  { value: 'medical_history', label: 'Medical History Document' },
  { value: 'other', label: 'Other Medical Record' },
]

export const ALLOWED_DOCUMENT_EXTENSIONS = new Set(['pdf', 'jpg', 'jpeg', 'png'])
export const MAX_DOCUMENT_SIZE_BYTES = 10 * 1024 * 1024

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

export function validateClientDocument(file: File): string | null {
  const parts = file.name.toLowerCase().split('.')
  const ext = parts.length > 1 ? parts[parts.length - 1] : ''
  if (!ALLOWED_DOCUMENT_EXTENSIONS.has(ext)) {
    return 'Unsupported format. Please select a PDF, JPG, JPEG, or PNG file.'
  }
  if (file.size === 0) {
    return 'Selected file is empty.'
  }
  if (file.size > MAX_DOCUMENT_SIZE_BYTES) {
    return 'File exceeds the 10 MB size limit.'
  }
  return null
}

export function uploadEncounterDocument(
  encounterId: string,
  file: File,
  category: DocumentCategory,
  onProgress?: (percent: number) => void,
): Promise<PatientDocumentResponse> {
  return new Promise((resolve, reject) => {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('category', category)

    const xhr = new XMLHttpRequest()
    xhr.open(
      'POST',
      `${API_BASE_URL}/encounters/${encodeURIComponent(encounterId)}/documents`,
    )
    xhr.withCredentials = true

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.min(100, Math.round((event.loaded / event.total) * 100)))
      }
    }

    xhr.onload = () => {
      let detail = `Upload failed (${xhr.status}).`
      try {
        const parsed = JSON.parse(xhr.responseText) as
          | PatientDocumentResponse
          | { detail?: string }
        if (xhr.status >= 200 && xhr.status < 300) {
          onProgress?.(100)
          resolve(parsed as PatientDocumentResponse)
          return
        }
        if ('detail' in parsed && typeof parsed.detail === 'string') {
          detail = parsed.detail
        }
      } catch {
        // Keep generic error message when response is not JSON.
      }
      reject(new ApiError(xhr.status, detail))
    }

    xhr.onerror = () => {
      reject(new ApiError(0, 'Network error while uploading document.'))
    }

    xhr.send(formData)
  })
}

export function fetchEncounterDocuments(
  encounterId: string,
  signal?: AbortSignal,
): Promise<PatientDocumentResponse[]> {
  return apiRequest<PatientDocumentResponse[]>(
    `/encounters/${encodeURIComponent(encounterId)}/documents`,
    { signal },
  )
}

export function fetchPatientDocuments(
  patientId: string,
  signal?: AbortSignal,
): Promise<PatientDocumentResponse[]> {
  return apiRequest<PatientDocumentResponse[]>(
    `/patients/${encodeURIComponent(patientId)}/documents`,
    { signal },
  )
}

export async function fetchDocumentBlob(
  documentId: string,
  disposition: 'inline' | 'attachment',
): Promise<Blob> {
  const response = await fetch(
    `${API_BASE_URL}/documents/${encodeURIComponent(documentId)}/download?disposition=${disposition}`,
    { credentials: 'include' },
  )
  if (!response.ok) {
    let message = `Could not retrieve document (${response.status}).`
    try {
      const data = (await response.json()) as { detail?: string }
      if (typeof data.detail === 'string' && data.detail.trim()) {
        message = data.detail
      }
    } catch {
      // Keep default message.
    }
    throw new ApiError(response.status, message)
  }
  return response.blob()
}
