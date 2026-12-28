import type {
  AtomicTransferRequest,
  HospitalRole,
  TransferRecordResponse,
  TransferStatus,
} from '../types/api.ts'
import { apiRequest } from './api.ts'

export const ATOMIC_TRANSFER_ROLES: ReadonlySet<HospitalRole> = new Set([
  'administrator',
  'emergency_coordinator',
  'physician',
  'triage_nurse',
])

export function canExecuteAtomicTransfer(role: HospitalRole | undefined): boolean {
  return role !== undefined && ATOMIC_TRANSFER_ROLES.has(role)
}

export function executeAtomicTransfer(
  payload: AtomicTransferRequest,
): Promise<TransferRecordResponse> {
  return apiRequest<TransferRecordResponse>('/transfers/execute', {
    method: 'POST',
    body: payload,
  })
}

export function fetchTransferHistory(
  params: { status?: TransferStatus; encounter_id?: string; department?: string } = {},
  signal?: AbortSignal,
): Promise<TransferRecordResponse[]> {
  const query = new URLSearchParams()
  if (params.status) query.set('status', params.status)
  if (params.encounter_id) query.set('encounter_id', params.encounter_id)
  if (params.department) query.set('department', params.department)
  const suffix = query.toString()
  return apiRequest<TransferRecordResponse[]>(
    `/transfers/history${suffix ? `?${suffix}` : ''}`,
    { signal },
  )
}
