import { apiRequest } from './api.ts'
import type {
  CategoryAvailabilityResponse,
  ConsumableStockResponse,
  EquipmentAlertItem,
  EquipmentAssignmentResponse,
  EquipmentAssignmentTarget,
  EquipmentAuditHistoryResponse,
  EquipmentCategoryResponse,
  EquipmentDetailResponse,
  EquipmentDeviceResponse,
  EquipmentRequestResponse,
  EquipmentRequestStatus,
  EquipmentStatus,
  EquipmentSummaryResponse,
  MaintenanceRecordResponse,
  MaintenanceStatus,
  MaintenanceType,
} from '../types/api.ts'

export function fetchEquipmentSummary(
  signal?: AbortSignal,
): Promise<EquipmentSummaryResponse> {
  return apiRequest<EquipmentSummaryResponse>('/equipment/summary', { signal })
}

export function fetchEquipmentCategories(
  signal?: AbortSignal,
): Promise<EquipmentCategoryResponse[]> {
  return apiRequest<EquipmentCategoryResponse[]>('/equipment/categories', { signal })
}

export function createEquipmentCategory(payload: {
  name: string
  description?: string
  image_url?: string
  usage_description?: string
}): Promise<EquipmentCategoryResponse> {
  return apiRequest<EquipmentCategoryResponse>('/equipment/categories', {
    method: 'POST',
    body: payload,
  })
}

export function fetchEquipmentDevices(
  params: {
    q?: string
    department?: string
    category?: string
    status?: EquipmentStatus
  } = {},
  signal?: AbortSignal,
): Promise<EquipmentDeviceResponse[]> {
  const search = new URLSearchParams()
  if (params.q?.trim()) search.set('q', params.q.trim())
  if (params.department?.trim()) search.set('department', params.department.trim())
  if (params.category?.trim()) search.set('category', params.category.trim())
  if (params.status) search.set('status', params.status)
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<EquipmentDeviceResponse[]>(`/equipment/devices${suffix}`, { signal })
}

export function fetchEquipmentDetail(
  deviceId: string,
  signal?: AbortSignal,
): Promise<EquipmentDetailResponse> {
  return apiRequest<EquipmentDetailResponse>(
    `/equipment/devices/${encodeURIComponent(deviceId)}`,
    { signal },
  )
}

export function createEquipmentDevice(payload: {
  equipment_code: string
  name: string
  category: string
  equipment_type: string
  manufacturer?: string
  model_number?: string
  serial_number?: string
  department: string
  location: string
  purchase_date?: string
  warranty_expiry_date?: string
  last_maintenance_date?: string
  maintenance_due_date?: string
  image_url?: string
  usage_description?: string
  status?: EquipmentStatus
}): Promise<EquipmentDeviceResponse> {
  return apiRequest<EquipmentDeviceResponse>('/equipment/devices', {
    method: 'POST',
    body: payload,
  })
}

export function updateEquipmentDevice(
  deviceId: string,
  payload: Partial<{
    name: string
    category: string
    equipment_type: string
    manufacturer: string
    model_number: string
    serial_number: string
    department: string
    location: string
    purchase_date: string
    warranty_expiry_date: string
    last_maintenance_date: string
    maintenance_due_date: string
    image_url: string
    usage_description: string
    status: EquipmentStatus
  }>,
): Promise<EquipmentDeviceResponse> {
  return apiRequest<EquipmentDeviceResponse>(
    `/equipment/devices/${encodeURIComponent(deviceId)}`,
    { method: 'PATCH', body: payload },
  )
}

export function assignEquipmentDevice(
  deviceId: string,
  payload: {
    target_type: EquipmentAssignmentTarget
    patient_id?: string
    encounter_id?: string
    target_department?: string
    target_location?: string
    expected_return_at?: string
    notes?: string
  },
): Promise<EquipmentAssignmentResponse> {
  return apiRequest<EquipmentAssignmentResponse>(
    `/equipment/devices/${encodeURIComponent(deviceId)}/assign`,
    { method: 'POST', body: payload },
  )
}

export function returnEquipmentDevice(
  deviceId: string,
  returnNotes?: string,
): Promise<EquipmentDeviceResponse> {
  return apiRequest<EquipmentDeviceResponse>(
    `/equipment/devices/${encodeURIComponent(deviceId)}/return`,
    { method: 'POST', body: { return_notes: returnNotes } },
  )
}

export function inspectEquipmentDevice(
  deviceId: string,
  payload: {
    cleaning_confirmed: boolean
    safety_check_confirmed: boolean
    notes?: string
  },
): Promise<EquipmentDeviceResponse> {
  return apiRequest<EquipmentDeviceResponse>(
    `/equipment/devices/${encodeURIComponent(deviceId)}/inspect`,
    { method: 'POST', body: payload },
  )
}

export function fetchEquipmentAssignments(
  activeOnly = false,
  signal?: AbortSignal,
): Promise<EquipmentAssignmentResponse[]> {
  return apiRequest<EquipmentAssignmentResponse[]>(
    `/equipment/assignments?active_only=${activeOnly ? 'true' : 'false'}`,
    { signal },
  )
}

export function fetchMaintenanceRecords(
  signal?: AbortSignal,
): Promise<MaintenanceRecordResponse[]> {
  return apiRequest<MaintenanceRecordResponse[]>('/equipment/maintenance', { signal })
}

export function createMaintenanceRecord(payload: {
  device_id: string
  maintenance_type: MaintenanceType
  description: string
  technician_name: string
  scheduled_date?: string
  mark_under_maintenance: boolean
}): Promise<MaintenanceRecordResponse> {
  return apiRequest<MaintenanceRecordResponse>('/equipment/maintenance', {
    method: 'POST',
    body: payload,
  })
}

export function updateMaintenanceRecord(
  recordId: string,
  payload: {
    status: MaintenanceStatus
    technician_name?: string
    resolution_notes?: string
    next_maintenance_due_date?: string
    restore_available?: boolean
  },
): Promise<MaintenanceRecordResponse> {
  return apiRequest<MaintenanceRecordResponse>(
    `/equipment/maintenance/${encodeURIComponent(recordId)}`,
    { method: 'PATCH', body: payload },
  )
}

export function fetchConsumables(
  signal?: AbortSignal,
): Promise<ConsumableStockResponse[]> {
  return apiRequest<ConsumableStockResponse[]>('/equipment/consumables', { signal })
}

export function createConsumable(payload: {
  item_code: string
  name: string
  category: string
  unit: string
  available_quantity: number
  minimum_stock_level: number
  department: string
  expiry_date?: string
  supplier_name?: string
  supplier_contact?: string
}): Promise<ConsumableStockResponse> {
  return apiRequest<ConsumableStockResponse>('/equipment/consumables', {
    method: 'POST',
    body: payload,
  })
}

export function updateConsumable(
  itemId: string,
  payload: {
    available_quantity?: number
    minimum_stock_level?: number
    expiry_date?: string
    supplier_name?: string
    supplier_contact?: string
  },
): Promise<ConsumableStockResponse> {
  return apiRequest<ConsumableStockResponse>(
    `/equipment/consumables/${encodeURIComponent(itemId)}`,
    { method: 'PATCH', body: payload },
  )
}

export function fetchEquipmentAlerts(
  signal?: AbortSignal,
): Promise<EquipmentAlertItem[]> {
  return apiRequest<EquipmentAlertItem[]>('/equipment/alerts', { signal })
}

export function fetchEquipmentHistory(
  params: { q?: string; date_from?: string; date_to?: string } = {},
  signal?: AbortSignal,
): Promise<EquipmentAuditHistoryResponse[]> {
  const search = new URLSearchParams()
  if (params.q?.trim()) search.set('q', params.q.trim())
  if (params.date_from) search.set('date_from', params.date_from)
  if (params.date_to) search.set('date_to', params.date_to)
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<EquipmentAuditHistoryResponse[]>(`/equipment/history${suffix}`, { signal })
}

export function seedSampleEquipmentIfEmpty(): Promise<{
  devices_created: number
  consumables_created: number
}> {
  return apiRequest('/equipment/dev-seed-sample', { method: 'POST' })
}

export function fetchCategoryAvailability(
  category: string,
  signal?: AbortSignal,
): Promise<CategoryAvailabilityResponse> {
  return apiRequest<CategoryAvailabilityResponse>(
    `/equipment/availability?category=${encodeURIComponent(category)}`,
    { signal },
  )
}

export function fetchEquipmentRequests(
  params: { mine_only?: boolean; status?: EquipmentRequestStatus } = {},
  signal?: AbortSignal,
): Promise<EquipmentRequestResponse[]> {
  const search = new URLSearchParams()
  if (params.mine_only) search.set('mine_only', 'true')
  if (params.status) search.set('status', params.status)
  const suffix = search.toString() ? `?${search.toString()}` : ''
  return apiRequest<EquipmentRequestResponse[]>(`/equipment/requests${suffix}`, { signal })
}

export function submitEquipmentRequest(payload: {
  category: string
  requested_quantity: number
  department: string
  patient_code?: string
  purpose: string
}): Promise<EquipmentRequestResponse> {
  return apiRequest<EquipmentRequestResponse>('/equipment/requests', {
    method: 'POST',
    body: payload,
  })
}

export function approveEquipmentRequest(
  requestId: string,
  notes?: string,
): Promise<EquipmentRequestResponse> {
  return apiRequest<EquipmentRequestResponse>(
    `/equipment/requests/${encodeURIComponent(requestId)}/approve`,
    { method: 'POST', body: { notes } },
  )
}

export function rejectEquipmentRequest(
  requestId: string,
  notes?: string,
): Promise<EquipmentRequestResponse> {
  return apiRequest<EquipmentRequestResponse>(
    `/equipment/requests/${encodeURIComponent(requestId)}/reject`,
    { method: 'POST', body: { notes } },
  )
}

export function cancelEquipmentRequest(
  requestId: string,
): Promise<EquipmentRequestResponse> {
  return apiRequest<EquipmentRequestResponse>(
    `/equipment/requests/${encodeURIComponent(requestId)}/cancel`,
    { method: 'POST' },
  )
}

export function assignDeviceForRequest(
  requestId: string,
  payload: { device_id: string; patient_code?: string; notes?: string },
): Promise<EquipmentRequestResponse> {
  return apiRequest<EquipmentRequestResponse>(
    `/equipment/requests/${encodeURIComponent(requestId)}/assign`,
    { method: 'POST', body: payload },
  )
}

export function returnDeviceWithCondition(
  deviceId: string,
  payload: {
    condition: 'good' | 'needs_inspection' | 'damaged'
    mark_unavailable_if_damaged?: boolean
    return_notes?: string
  },
): Promise<{ device_code: string; status: string; status_label: string; message: string }> {
  return apiRequest(`/equipment/devices/${encodeURIComponent(deviceId)}/condition-return`, {
    method: 'POST',
    body: payload,
  })
}
