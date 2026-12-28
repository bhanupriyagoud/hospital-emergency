export type HospitalRole =
  | 'emergency_coordinator'
  | 'physician'
  | 'triage_nurse'
  | 'ambulance_dispatcher'
  | 'supply_manager'
  | 'administrator'
  | 'patient'

export type PriorityLevel = 'P1' | 'P2' | 'P3' | 'P4'

export type Gender = 'male' | 'female' | 'other' | 'prefer_not_to_say'

export type CaseStatus =
  | 'incoming_ems'
  | 'triaged'
  | 'awaiting_bed'
  | 'in_treatment'
  | 'discharged'
  | 'transferred'

export type BedRequirement = 'undecided' | 'required' | 'not_required'

export type BedAllocationStatus =
  | 'none'
  | 'not_required'
  | 'awaiting_bed'
  | 'held'
  | 'assigned'
  | 'released'

export type BedStatus = 'available' | 'held' | 'occupied' | 'maintenance'

export type BedHoldStatus = 'active' | 'confirmed' | 'released' | 'expired'

export type WaitingListStatus =
  | 'waiting'
  | 'bed_available'
  | 'allocated'
  | 'cancelled'

export interface DepartmentOccupancyDetailResponse {
  id: string
  code: string
  name: string
  is_active?: boolean
  total_beds: number
  available_beds: number
  occupied_beds: number
  reserved_beds: number
  maintenance_beds: number
  occupancy_percentage: number
  staff_count?: number
  on_duty_staff_count?: number
}

export interface BedSummaryResponse {
  total_beds: number
  available_beds: number
  occupied_beds: number
  reserved_beds: number
  maintenance_beds: number
  waiting_count: number
  bed_available_alerts: number
}

export interface BedItemResponse {
  id: string
  bed_code: string
  department: string
  bed_category: string
  bed_type: string
  floor_or_ward: string
  status: BedStatus
  current_encounter_id: string | null
  current_encounter_code: string | null
  current_patient_code: string | null
  current_patient_name: string | null
  active_hold_id: string | null
  hold_expires_at: string | null
  is_synthetic: boolean
}

export interface WaitingListEntryResponse {
  id: string
  encounter_id: string
  encounter_code: string
  patient_id: string
  patient_code: string
  patient_name: string
  required_department: string
  required_bed_type: string
  clinical_priority: PriorityLevel
  waiting_minutes: number
  queue_position: number | null
  status: WaitingListStatus
  status_label: string
  created_at: string
}

export interface BedAllocationHistoryResponse {
  id: string
  encounter_id: string | null
  patient_code: string | null
  patient_name: string | null
  action: string
  previous_bed_code: string | null
  new_bed_code: string | null
  staff_name: string
  allocated_at: string | null
  ended_at: string | null
  notes: string | null
  created_at: string
}

export interface DischargeResponse {
  encounter_id: string
  encounter_code: string
  released_bed_code: string | null
  message: string
  eligible_waiting_patients: WaitingListEntryResponse[]
}

export interface TransferBedResponse {
  encounter_id: string
  encounter_code: string
  previous_bed_code: string | null
  new_bed_code: string
  destination_department: string
  transfer_code: string
  message: string
  eligible_waiting_patients: WaitingListEntryResponse[]
}

export interface BedHoldResponse {
  id: string
  bed_id: string
  bed_code: string
  department: string
  encounter_id: string
  status: BedHoldStatus
  expires_at: string
  confirmed_at: string | null
  released_at: string | null
}

export interface BedDecisionResponse {
  encounter_id: string
  encounter_code: string
  department: string
  bed_requirement: BedRequirement
  bed_allocation_status: BedAllocationStatus
  encounter_status: string
  available_beds: BedItemResponse[]
  active_hold: BedHoldResponse | null
  assigned_bed: BedItemResponse | null
  message: string
}

export interface PatientResponse {
  id: string
  patient_code: string
  full_name: string
  age: number
  gender: Gender
  contact_number: string
  address: string
  registered_at: string
  is_synthetic: boolean
}

export interface EncounterResponse {
  id: string
  encounter_code: string
  patient_id: string
  patient_code: string
  patient_name: string
  age: number
  gender: Gender
  contact_number: string
  address: string
  department: string
  chief_complaint: string | null
  required_bed_category: string | null
  required_equipment: string | null
  registered_at: string
  arrived_at: string
  wait_minutes: number
  status: CaseStatus
  status_label: string
  triage_priority: PriorityLevel
  bed_requirement: BedRequirement
  bed_requirement_label: string
  bed_allocation_status: BedAllocationStatus
  bed_allocation_status_label: string
  assigned_bed_id: string | null
  assigned_bed_code: string | null
  active_hold_id: string | null
  hold_expires_at: string | null
  version?: number
  is_synthetic: boolean
}

export interface EncounterUpdatePayload {
  version: number
  triage_priority?: PriorityLevel
  priority_reason?: string
  status?: CaseStatus
  department?: string
  chief_complaint?: string
}

export interface SupervisorOverrideResponse {
  override_id: string
  bed_id: string
  bed_code: string
  action: string
  outcome: string
  reason: string
  message: string
}

export interface RecentEncountersPageResponse {
  items: EncounterResponse[]
  total: number
  page: number
  page_size: number
  total_pages: number
}

export interface PatientEncounterCreatePayload {
  full_name: string
  age: number
  gender: Gender
  contact_number: string
  address: string
  department: string
  triage_priority: PriorityLevel
  status: CaseStatus
  chief_complaint?: string
  required_bed_category?: string
  required_equipment?: string
}

export interface PatientEncounterCreateResponse {
  patient: PatientResponse
  encounter: EncounterResponse
}

export interface SearchResultItem {
  type: 'encounter' | 'patient' | 'case'
  id: string
  primary_code: string
  secondary_code: string | null
  title: string
  subtitle: string
  department_or_zone: string
  priority: PriorityLevel | null
  status: string | null
  timestamp: string
  age: number | null
  gender: Gender | null
  contact_number: string | null
  address: string | null
  chief_complaint: string | null
  is_synthetic: boolean
}

export interface SearchResponse {
  query: string
  results: SearchResultItem[]
  total: number
}

export type StaffApprovalStatus = 'pending' | 'approved' | 'rejected'

export type StaffAvailabilityStatus =
  | 'on_duty'
  | 'available'
  | 'on_break'
  | 'off_duty'
  | 'on_leave'
  | 'unavailable'

export interface StaffMemberResponse {
  id: string
  staff_code: string
  username: string
  full_name: string
  email: string
  role: HospitalRole
  role_label: string
  department: string | null
  availability_status: StaffAvailabilityStatus
  availability_label: string
  shift_details: string | null
  approval_status: StaffApprovalStatus
  approval_label: string
  is_active: boolean
  eligible_for_duty: boolean
  approved_at: string | null
  created_at: string
}

export interface StaffSummaryResponse {
  total_registered: number
  approved_count: number
  pending_count: number
  rejected_count: number
  active_count: number
  inactive_count: number
  on_duty_count: number
  available_count: number
  off_duty_count: number
  on_leave_count: number
  eligible_for_duty_count: number
}

export interface StaffRosterPageResponse {
  summary: StaffSummaryResponse
  items: StaffMemberResponse[]
  is_admin_view: boolean
}

export interface UserPublic {
  id: string
  staff_code?: string | null
  username: string
  email: string
  full_name: string
  role: HospitalRole
  role_label: string
  department?: string | null
  approval_status?: StaffApprovalStatus
  availability_status?: StaffAvailabilityStatus
  shift_details?: string | null
  is_active: boolean
  must_change_password?: boolean
  created_at: string
}

export interface AdminOverviewResponse {
  total_patients: number
  active_emergency_cases: number
  total_staff: number
  pending_staff_approvals: number
  approved_staff: number
  active_staff: number
  inactive_staff: number
  on_duty_staff: number
  off_duty_staff: number
  on_leave_staff: number
  total_beds: number
  available_beds: number
  occupied_beds: number
  held_beds: number
  maintenance_beds: number
  patients_awaiting_beds: number
  total_equipment?: number
  available_equipment?: number
  in_use_equipment?: number
  maintenance_equipment?: number
  pending_transfers: number
  priority_distribution: PriorityBreakdownItem[]
  equipment_summary: EquipmentItemResponse[]
  recent_audit_logs: ActivityEventResponse[]
  generated_at: string
}

export interface PermissionCatalogItem {
  key: string
  label: string
  description: string
}

export interface RolePermissionEntry {
  role: HospitalRole
  role_label: string
  permissions: Record<string, boolean>
}

export interface RolePermissionsMatrixResponse {
  catalog: PermissionCatalogItem[]
  roles: RolePermissionEntry[]
}

export interface AdminReportResponse {
  report_type: string
  title: string
  columns: string[]
  rows: Array<Record<string, string | number | null>>
  summary: Record<string, string | number>
  generated_at: string
}

export type TransferDirection = 'incoming' | 'outgoing'
export type TransferStatus = 'pending' | 'in_transit' | 'completed' | 'failed' | 'cancelled'

export interface AuthSessionResponse {
  user: UserPublic
  expires_at: string
  default_route: string
}

export interface LoginPayload {
  identifier: string
  password: string
  remember_me: boolean
}

export interface RegisterPayload {
  full_name: string
  email: string
  role: HospitalRole
  password: string
}

export interface KpiSummary {
  active_cases: number
  critical_cases: number
  emergent_cases: number
  waiting_cases: number
  avg_wait_minutes: number | null
  available_beds: number
  held_beds: number
  occupied_beds: number
  total_beds: number
  occupancy_percentage: number
  patients_awaiting_beds: number
  patients_no_bed_required: number
  pending_transfers: number
  incoming_transfers: number
  outgoing_transfers: number
  urgent_transfers: number
}

export interface PriorityBreakdownItem {
  level: PriorityLevel
  label: string
  target_wait: string
  count: number
  percentage: number
}

export interface DepartmentOccupancyItem {
  id: string
  code: string
  department: string
  occupied: number
  total: number
  available: number
  status: 'normal' | 'high' | 'critical'
}

export interface EquipmentItemResponse {
  id: string
  name: string
  category: string
  available: number
  in_use: number
  maintenance: number
  total: number
}

export interface StaffGroupResponse {
  id: string
  role: string
  unit: string
  on_duty: number
  total: number
  on_break: number
}

export interface QueueCaseResponse {
  id: string
  case_id: string
  priority: PriorityLevel
  complaint: string
  zone: string
  arrival_time: string
  wait_minutes: number
  status: string
  assigned_role: string
  is_synthetic: boolean
}

export interface TransferResponse {
  id: string
  transfer_code: string
  direction: 'incoming' | 'outgoing'
  from_unit: string
  to_unit: string
  priority: PriorityLevel
  status: 'pending' | 'in_transit' | 'completed' | 'cancelled'
  assigned_dispatcher_id?: string | null
  assigned_dispatcher_name?: string | null
  notes?: string | null
  requested_at: string
  is_synthetic: boolean
}

export interface ActivityEventResponse {
  id: string
  category: string
  summary: string
  actor: string
  tone: 'critical' | 'warning' | 'success' | 'info'
  created_at: string
  is_synthetic: boolean
}

export interface DashboardSummaryResponse {
  kpis: KpiSummary
  priority_distribution: PriorityBreakdownItem[]
  bed_occupancy: DepartmentOccupancyItem[]
  equipment: EquipmentItemResponse[]
  staff: StaffGroupResponse[]
  patient_queue: EncounterResponse[]
  recent_activity: ActivityEventResponse[]
  has_synthetic_data: boolean
  generated_at: string
}

/* Full Medical Equipment Management types */
export type EquipmentStatus =
  | 'available'
  | 'in_use'
  | 'reserved'
  | 'under_maintenance'
  | 'pending_inspection'
  | 'unavailable'

export type EquipmentAssignmentTarget = 'patient' | 'department' | 'location'

export type EquipmentAssignmentStatus = 'active' | 'returned' | 'cancelled'

export type MaintenanceType =
  | 'preventive'
  | 'fault_repair'
  | 'calibration'
  | 'inspection'

export type MaintenanceStatus =
  | 'scheduled'
  | 'in_progress'
  | 'completed'
  | 'cancelled'

export interface EquipmentCategoryResponse {
  id: string
  name: string
  description: string | null
  image_url: string | null
  usage_description: string | null
  is_default: boolean
  device_count: number
}

export interface EquipmentSummaryResponse {
  total_equipment: number
  available_equipment: number
  in_use_equipment: number
  reserved_equipment: number
  under_maintenance_equipment: number
  pending_inspection_equipment: number
  unavailable_equipment: number
  overdue_maintenance_count: number
  low_stock_alert_count: number
  expiring_consumable_count: number
}

export interface ActiveEquipmentAssignment {
  id: string
  target_type: EquipmentAssignmentTarget
  patient_id: string | null
  patient_code: string | null
  patient_name: string | null
  encounter_id: string | null
  target_department: string | null
  target_location: string | null
  assigned_by_name: string
  assigned_at: string
  expected_return_at: string | null
  notes: string | null
}

export interface EquipmentDeviceResponse {
  id: string
  equipment_code: string
  name: string
  category: string
  equipment_type: string
  manufacturer: string | null
  model_number: string | null
  serial_number: string | null
  department: string
  location: string
  purchase_date: string | null
  warranty_expiry_date: string | null
  last_maintenance_date: string | null
  maintenance_due_date: string | null
  maintenance_overdue: boolean
  maintenance_status_label: string
  image_url: string | null
  usage_description: string | null
  total_quantity: number
  available_quantity: number
  in_use_quantity: number
  maintenance_quantity: number
  status: EquipmentStatus
  status_label: string
  active_assignment: ActiveEquipmentAssignment | null
  is_synthetic: boolean
  created_at: string
  updated_at: string
}

export interface EquipmentAssignmentResponse {
  id: string
  device_id: string
  equipment_code: string
  equipment_name: string
  category: string
  target_type: EquipmentAssignmentTarget
  patient_id: string | null
  patient_code: string | null
  patient_name: string | null
  encounter_id: string | null
  target_department: string | null
  target_location: string | null
  assigned_by_name: string
  assigned_at: string
  expected_return_at: string | null
  notes: string | null
  status: EquipmentAssignmentStatus
  returned_at: string | null
  returned_by_name: string | null
  return_notes: string | null
  inspected_at: string | null
  inspected_by_name: string | null
  cleaning_confirmed: boolean
  safety_check_confirmed: boolean
}

export interface MaintenanceRecordResponse {
  id: string
  device_id: string
  equipment_code: string
  equipment_name: string
  department: string
  maintenance_type: MaintenanceType
  maintenance_type_label: string
  description: string
  technician_name: string
  scheduled_date: string | null
  started_at: string | null
  completed_at: string | null
  status: MaintenanceStatus
  status_label: string
  resolution_notes: string | null
  reported_by_name: string
  created_at: string
  updated_at: string
}

export interface ConsumableStockResponse {
  id: string
  item_code: string
  name: string
  category: string
  unit: string
  available_quantity: number
  minimum_stock_level: number
  department: string
  expiry_date: string | null
  supplier_name: string | null
  supplier_contact: string | null
  low_stock: boolean
  expiring_soon: boolean
  updated_at: string
}

export interface EquipmentAlertItem {
  id: string
  alert_type: 'overdue_maintenance' | 'low_stock' | 'expiring_soon' | 'pending_inspection'
  severity: 'critical' | 'warning' | 'info'
  title: string
  message: string
  department: string
  reference_code: string
  due_date: string | null
}

export interface EquipmentAuditHistoryResponse {
  id: string
  device_id: string | null
  equipment_code: string
  equipment_name: string
  event_type: string
  previous_status: string | null
  new_status: string | null
  details: string
  staff_name: string
  created_at: string
}

export interface EquipmentDetailResponse {
  device: EquipmentDeviceResponse
  assignments: EquipmentAssignmentResponse[]
  maintenance_records: MaintenanceRecordResponse[]
  history: EquipmentAuditHistoryResponse[]
}

export type EquipmentRequestStatus =
  | 'pending'
  | 'approved'
  | 'rejected'
  | 'assigned'
  | 'returned'
  | 'cancelled'

export interface DepartmentAvailabilityRow {
  department: string
  total: number
  available: number
  in_use: number
  reserved: number
  under_maintenance: number
  unavailable: number
}

export interface CategoryAvailabilityResponse {
  category: string
  image_url: string | null
  usage_description: string | null
  total_quantity: number
  available_quantity: number
  in_use_quantity: number
  reserved_quantity: number
  under_maintenance_quantity: number
  pending_inspection_quantity: number
  unavailable_quantity: number
  condition_summary: string
  department_summary: DepartmentAvailabilityRow[]
  devices: EquipmentDeviceResponse[]
  last_updated_at: string | null
}

export interface EquipmentRequestResponse {
  id: string
  request_code: string
  category: string
  requested_quantity: number
  department: string
  patient_code: string | null
  encounter_id: string | null
  purpose: string
  status: EquipmentRequestStatus
  status_label: string
  requested_by_user_id: string | null
  requested_by_name: string
  reviewed_by_name: string | null
  reviewed_at: string | null
  review_notes: string | null
  assigned_device_codes: string | null
  assigned_at: string | null
  returned_at: string | null
  created_at: string
  updated_at: string
}

export type DocumentCategory =
  | 'checkup_report'
  | 'prescription'
  | 'blood_test'
  | 'xray_scan'
  | 'medical_history'
  | 'other'

export interface PatientDocumentResponse {
  id: string
  document_code: string
  patient_id: string
  patient_code: string
  encounter_id: string
  encounter_code: string
  category: DocumentCategory
  category_label: string
  original_filename: string
  file_extension: string
  mime_type: string
  file_size_bytes: number
  uploaded_by_user_id: string | null
  uploaded_by_name: string
  uploaded_at: string
}

/* Atomic Resource Bundle Allocation types */
export type ResourceHoldStatus =
  | 'requested'
  | 'held'
  | 'confirmed'
  | 'expired'
  | 'cancelled'

export interface ResourceBundleHoldRequest {
  encounter_id: string
  require_bed: boolean
  bed_category?: string | null
  equipment_categories: string[]
  staff_role?: HospitalRole | null
  hold_minutes?: number
  notes?: string | null
}

export interface ResourceBundleItemResponse {
  id: string
  resource_type: 'bed' | 'equipment' | 'staff' | string
  resource_id: string
  resource_code: string
  resource_label: string
  is_active: boolean
  released_at: string | null
}

export interface ResourceBundleResponse {
  id: string
  bundle_code: string
  encounter_id: string
  encounter_code: string
  patient_id: string
  patient_code: string
  department: string
  required_bed_category: string | null
  required_equipment_categories: string[]
  required_staff_role: string | null
  status: ResourceHoldStatus
  created_at: string
  expires_at: string
  confirmed_at: string | null
  cancelled_at: string | null
  expired_at: string | null
  notes: string | null
  items: ResourceBundleItemResponse[]
}

export interface ExpireOverdueBundlesResponse {
  expired_count: number
  expired_bundle_codes: string[]
}

/* Atomic Patient Transfer types */
export interface AtomicTransferRequest {
  encounter_id: string
  destination_department: string
  reason: string
  require_bed: boolean
  destination_bed_category?: string | null
  destination_equipment_categories?: string[] | null
  destination_staff_role?: HospitalRole | null
  notes?: string | null
}

export interface TransferRecordResponse {
  id: string
  transfer_code: string
  encounter_id: string | null
  encounter_code: string | null
  patient_id: string | null
  patient_code: string | null
  direction: TransferDirection
  from_unit: string
  to_unit: string
  source_bed_id: string | null
  source_bed_code: string | null
  destination_bed_id: string | null
  destination_bed_code: string | null
  source_bundle_id: string | null
  destination_bundle_id: string | null
  priority: PriorityLevel
  status: TransferStatus
  requested_by_user_id: string | null
  requested_by_name: string | null
  reason: string | null
  failure_reason: string | null
  notes: string | null
  requested_at: string
  completed_at: string | null
  failed_at: string | null
  assigned_resources: string[]
  released_resources: string[]
  message: string | null
}
