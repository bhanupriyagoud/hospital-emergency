import { apiRequest } from './api.ts'
import type {
  ActivityEventResponse,
  DashboardSummaryResponse,
  DepartmentOccupancyItem,
  EquipmentItemResponse,
  PriorityLevel,
  QueueCaseResponse,
  StaffGroupResponse,
  TransferResponse,
} from '../types/api.ts'

export function fetchDashboardSummary(
  signal?: AbortSignal,
): Promise<DashboardSummaryResponse> {
  return apiRequest<DashboardSummaryResponse>('/dashboard/summary', { signal })
}

export function fetchPatientQueue(
  params: { priority?: PriorityLevel; query?: string } = {},
  signal?: AbortSignal,
): Promise<QueueCaseResponse[]> {
  const search = new URLSearchParams()
  if (params.priority) search.set('priority', params.priority)
  if (params.query?.trim()) search.set('q', params.query.trim())
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<QueueCaseResponse[]>(`/cases${suffix}`, { signal })
}

export function fetchBedOccupancy(
  signal?: AbortSignal,
): Promise<DepartmentOccupancyItem[]> {
  return apiRequest<DepartmentOccupancyItem[]>('/beds', { signal })
}

export function fetchEquipment(
  signal?: AbortSignal,
): Promise<EquipmentItemResponse[]> {
  return apiRequest<EquipmentItemResponse[]>('/equipment', { signal })
}

export function fetchStaff(signal?: AbortSignal): Promise<StaffGroupResponse[]> {
  return apiRequest<StaffGroupResponse[]>('/staff', { signal })
}

export function fetchTransfers(
  signal?: AbortSignal,
): Promise<TransferResponse[]> {
  return apiRequest<TransferResponse[]>('/transfers', { signal })
}

export function fetchActivity(
  signal?: AbortSignal,
): Promise<ActivityEventResponse[]> {
  return apiRequest<ActivityEventResponse[]>('/activity', { signal })
}
