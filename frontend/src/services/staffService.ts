import { apiRequest } from './api.ts'
import type {
  HospitalRole,
  StaffApprovalStatus,
  StaffAvailabilityStatus,
  StaffMemberResponse,
  StaffRosterPageResponse,
} from '../types/api.ts'

export function fetchStaffRoster(
  params: {
    department?: string
    role?: HospitalRole
    availability?: StaffAvailabilityStatus
    approval_status?: StaffApprovalStatus
    q?: string
  } = {},
  signal?: AbortSignal,
): Promise<StaffRosterPageResponse> {
  const search = new URLSearchParams()
  if (params.department?.trim()) search.set('department', params.department.trim())
  if (params.role) search.set('role', params.role)
  if (params.availability) search.set('availability', params.availability)
  if (params.approval_status) search.set('approval_status', params.approval_status)
  if (params.q?.trim()) search.set('q', params.q.trim())
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<StaffRosterPageResponse>(`/staff/roster${suffix}`, { signal })
}

export function approveStaffAccount(userId: string): Promise<StaffMemberResponse> {
  return apiRequest<StaffMemberResponse>(
    `/staff/${encodeURIComponent(userId)}/approve`,
    { method: 'POST' },
  )
}

export function rejectStaffAccount(userId: string): Promise<StaffMemberResponse> {
  return apiRequest<StaffMemberResponse>(
    `/staff/${encodeURIComponent(userId)}/reject`,
    { method: 'POST' },
  )
}

export function activateStaffAccount(userId: string): Promise<StaffMemberResponse> {
  return apiRequest<StaffMemberResponse>(
    `/staff/${encodeURIComponent(userId)}/activate`,
    { method: 'POST' },
  )
}

export function deactivateStaffAccount(userId: string): Promise<StaffMemberResponse> {
  return apiRequest<StaffMemberResponse>(
    `/staff/${encodeURIComponent(userId)}/deactivate`,
    { method: 'POST' },
  )
}

export function updateStaffMember(
  userId: string,
  payload: {
    role?: HospitalRole
    department?: string
    availability_status?: StaffAvailabilityStatus
    shift_details?: string
  },
): Promise<StaffMemberResponse> {
  return apiRequest<StaffMemberResponse>(
    `/staff/${encodeURIComponent(userId)}`,
    { method: 'PATCH', body: payload },
  )
}

export function createAdminAccount(payload: {
  full_name: string
  email: string
  username?: string
  temporary_password: string
}): Promise<StaffMemberResponse> {
  return apiRequest<StaffMemberResponse>('/staff/admins', {
    method: 'POST',
    body: payload,
  })
}
