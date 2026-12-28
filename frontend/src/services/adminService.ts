import { API_BASE_URL, ApiError, apiRequest } from './api.ts'
import type {
  AdminOverviewResponse,
  AdminReportResponse,
  HospitalRole,
  PriorityLevel,
  RolePermissionEntry,
  RolePermissionsMatrixResponse,
  TransferDirection,
  TransferResponse,
  TransferStatus,
} from '../types/api.ts'

export function fetchAdminOverview(
  signal?: AbortSignal,
): Promise<AdminOverviewResponse> {
  return apiRequest<AdminOverviewResponse>('/admin/overview', { signal })
}

export function fetchRolePermissions(
  signal?: AbortSignal,
): Promise<RolePermissionsMatrixResponse> {
  return apiRequest<RolePermissionsMatrixResponse>('/admin/roles', { signal })
}

export function updateRolePermissions(
  role: HospitalRole,
  permissions: Record<string, boolean>,
): Promise<RolePermissionEntry> {
  return apiRequest<RolePermissionEntry>(
    `/admin/roles/${encodeURIComponent(role)}`,
    { method: 'PUT', body: { permissions } },
  )
}

export function fetchAdminReport(
  params: { report_type: string; start_date?: string; end_date?: string },
  signal?: AbortSignal,
): Promise<AdminReportResponse> {
  const sp = new URLSearchParams({ report_type: params.report_type })
  if (params.start_date) sp.set('start_date', params.start_date)
  if (params.end_date) sp.set('end_date', params.end_date)
  return apiRequest<AdminReportResponse>(`/admin/reports?${sp.toString()}`, { signal })
}

export async function downloadAdminReportCsv(params: {
  report_type: string
  start_date?: string
  end_date?: string
}): Promise<Blob> {
  const sp = new URLSearchParams({ report_type: params.report_type })
  if (params.start_date) sp.set('start_date', params.start_date)
  if (params.end_date) sp.set('end_date', params.end_date)
  const response = await fetch(`${API_BASE_URL}/admin/reports/export?${sp.toString()}`, {
    credentials: 'include',
  })
  if (!response.ok) {
    throw new ApiError(response.status, 'Could not export report CSV.')
  }
  return response.blob()
}

export function createTransferRequest(payload: {
  direction: TransferDirection
  from_unit: string
  to_unit: string
  priority: PriorityLevel
  notes?: string
}): Promise<TransferResponse> {
  return apiRequest<TransferResponse>('/transfers', {
    method: 'POST',
    body: payload,
  })
}

export function updateTransferRequest(
  transferId: string,
  payload: {
    status?: TransferStatus
    assigned_dispatcher_id?: string | null
    notes?: string
  },
): Promise<TransferResponse> {
  return apiRequest<TransferResponse>(
    `/transfers/${encodeURIComponent(transferId)}`,
    { method: 'PATCH', body: payload },
  )
}
