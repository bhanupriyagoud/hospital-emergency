import { apiRequest } from './api.ts'
import type {
  BedAllocationHistoryResponse,
  BedDecisionResponse,
  BedHoldResponse,
  BedItemResponse,
  BedStatus,
  BedSummaryResponse,
  DepartmentOccupancyDetailResponse,
  DischargeResponse,
  SupervisorOverrideResponse,
  TransferBedResponse,
  WaitingListEntryResponse,
} from '../types/api.ts'

// Departments
export function fetchDepartments(
  signal?: AbortSignal,
): Promise<DepartmentOccupancyDetailResponse[]> {
  return apiRequest<DepartmentOccupancyDetailResponse[]>('/departments', { signal })
}

export function createDepartment(payload: {
  code: string
  name: string
}): Promise<DepartmentOccupancyDetailResponse> {
  return apiRequest<DepartmentOccupancyDetailResponse>('/departments', {
    method: 'POST',
    body: payload,
  })
}

export function updateDepartment(
  deptId: string,
  payload: { code?: string; name?: string; is_active?: boolean },
): Promise<DepartmentOccupancyDetailResponse> {
  return apiRequest<DepartmentOccupancyDetailResponse>(
    `/departments/${encodeURIComponent(deptId)}`,
    { method: 'PATCH', body: payload },
  )
}

export function updateBedDetails(
  bedId: string,
  payload: {
    bed_code?: string
    department?: string
    bed_category?: string
    bed_type?: string
    floor_or_ward?: string
  },
): Promise<BedItemResponse> {
  return apiRequest<BedItemResponse>(`/beds/${encodeURIComponent(bedId)}`, {
    method: 'PATCH',
    body: payload,
  })
}

export function deleteBed(bedId: string): Promise<void> {
  return apiRequest<void>(`/beds/${encodeURIComponent(bedId)}`, {
    method: 'DELETE',
  })
}

export function supervisorOverrideBed(
  bedId: string,
  action: 'set_available' | 'set_maintenance',
  reason: string,
): Promise<SupervisorOverrideResponse> {
  return apiRequest<SupervisorOverrideResponse>(
    `/beds/${encodeURIComponent(bedId)}/override`,
    { method: 'POST', body: { action, reason } },
  )
}

// Summary, Beds & Maintenance
export function fetchBedSummary(
  signal?: AbortSignal,
): Promise<BedSummaryResponse> {
  return apiRequest<BedSummaryResponse>('/beds/summary', { signal })
}

export function fetchBedInventory(
  params: { department?: string; status?: BedStatus } = {},
  signal?: AbortSignal,
): Promise<BedItemResponse[]> {
  const search = new URLSearchParams()
  if (params.department?.trim()) search.set('department', params.department.trim())
  if (params.status) search.set('status', params.status)
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<BedItemResponse[]>(`/beds/inventory${suffix}`, { signal })
}

export function createBed(payload: {
  bed_code: string
  department: string
  bed_category: string
  bed_type: string
  floor_or_ward: string
}): Promise<BedItemResponse> {
  return apiRequest<BedItemResponse>('/beds/inventory', {
    method: 'POST',
    body: payload,
  })
}

export function updateBedStatus(
  bedId: string,
  status: 'available' | 'maintenance',
): Promise<BedItemResponse> {
  return apiRequest<BedItemResponse>(
    `/beds/${encodeURIComponent(bedId)}/status`,
    { method: 'PATCH', body: { status } },
  )
}

export function seedSampleBedsIfEmpty(): Promise<{
  departments_added: number
  beds_added: number
}> {
  return apiRequest('/beds/dev-seed-sample', { method: 'POST' })
}

// Waiting List & History
export function fetchWaitingList(
  signal?: AbortSignal,
): Promise<WaitingListEntryResponse[]> {
  return apiRequest<WaitingListEntryResponse[]>('/beds/waiting-list', { signal })
}

export function cancelWaitingEntry(
  entryId: string,
): Promise<WaitingListEntryResponse> {
  return apiRequest<WaitingListEntryResponse>(
    `/beds/waiting-list/${encodeURIComponent(entryId)}/cancel`,
    { method: 'POST' },
  )
}

export function fetchAllocationHistory(
  signal?: AbortSignal,
): Promise<BedAllocationHistoryResponse[]> {
  return apiRequest<BedAllocationHistoryResponse[]>('/beds/history', { signal })
}

// Allocation, Hold, Confirm, Release, Discharge & Transfer
export function markBedNotRequired(
  encounterId: string,
): Promise<BedDecisionResponse> {
  return apiRequest<BedDecisionResponse>(
    `/encounters/${encodeURIComponent(encounterId)}/bed-not-required`,
    { method: 'POST' },
  )
}

export function requestBedAvailability(
  encounterId: string,
): Promise<BedDecisionResponse> {
  return apiRequest<BedDecisionResponse>(
    `/encounters/${encodeURIComponent(encounterId)}/bed-request`,
    { method: 'POST' },
  )
}

export function placeBedHold(
  encounterId: string,
  bedId: string,
  holdMinutes = 10,
): Promise<BedHoldResponse> {
  return apiRequest<BedHoldResponse>(
    `/encounters/${encodeURIComponent(encounterId)}/bed-hold`,
    {
      method: 'POST',
      body: { bed_id: bedId, hold_minutes: holdMinutes },
    },
  )
}

export function confirmBedHold(holdId: string): Promise<BedHoldResponse> {
  return apiRequest<BedHoldResponse>(
    `/bed-holds/${encodeURIComponent(holdId)}/confirm`,
    { method: 'POST' },
  )
}

export function releaseBed(bedId: string): Promise<BedItemResponse> {
  return apiRequest<BedItemResponse>(
    `/beds/${encodeURIComponent(bedId)}/release`,
    { method: 'POST' },
  )
}

export function dischargeEncounter(
  encounterId: string,
  cleaningConfirmed: boolean,
  notes?: string,
): Promise<DischargeResponse> {
  return apiRequest<DischargeResponse>(
    `/encounters/${encodeURIComponent(encounterId)}/discharge`,
    {
      method: 'POST',
      body: { cleaning_confirmed: cleaningConfirmed, notes },
    },
  )
}

export function transferEncounterBed(
  encounterId: string,
  destinationBedId: string,
  notes?: string,
): Promise<TransferBedResponse> {
  return apiRequest<TransferBedResponse>(
    `/encounters/${encodeURIComponent(encounterId)}/transfer`,
    {
      method: 'POST',
      body: { destination_bed_id: destinationBedId, notes },
    },
  )
}
