"""Pydantic schemas for medical equipment, assignments, maintenance, consumables, alerts & history."""

from datetime import date, datetime
import uuid

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    EquipmentAssignmentStatus,
    EquipmentAssignmentTarget,
    EquipmentStatus,
    MaintenanceStatus,
    MaintenanceType,
)


class EquipmentCategoryCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    description: str | None = Field(default=None, max_length=240)
    image_url: str | None = Field(default=None, max_length=300)
    usage_description: str | None = Field(default=None, max_length=400)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Category name must be at least 2 characters.")
        return cleaned


class EquipmentCategoryResponse(BaseModel):
    id: uuid.UUID
    name: str
    description: str | None
    image_url: str | None = None
    usage_description: str | None = None
    is_default: bool
    device_count: int = 0


class EquipmentSummaryResponse(BaseModel):
    total_equipment: int
    available_equipment: int
    in_use_equipment: int
    reserved_equipment: int
    under_maintenance_equipment: int
    pending_inspection_equipment: int
    unavailable_equipment: int
    overdue_maintenance_count: int
    low_stock_alert_count: int
    expiring_consumable_count: int


class EquipmentDeviceCreateRequest(BaseModel):
    equipment_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    equipment_type: str = Field(min_length=2, max_length=80)
    manufacturer: str | None = Field(default=None, max_length=120)
    model_number: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    department: str = Field(min_length=2, max_length=120)
    location: str = Field(min_length=2, max_length=120)
    purchase_date: date | None = None
    warranty_expiry_date: date | None = None
    last_maintenance_date: date | None = None
    maintenance_due_date: date | None = None
    image_url: str | None = Field(default=None, max_length=300)
    usage_description: str | None = Field(default=None, max_length=400)
    status: EquipmentStatus = EquipmentStatus.AVAILABLE

    @field_validator("equipment_code", "name", "category", "equipment_type", "department", "location")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Field must contain at least 2 non-whitespace characters.")
        return cleaned

    @field_validator("manufacturer", "model_number", "serial_number", "image_url", "usage_description")
    @classmethod
    def strip_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class EquipmentDeviceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    equipment_type: str | None = Field(default=None, min_length=2, max_length=80)
    manufacturer: str | None = Field(default=None, max_length=120)
    model_number: str | None = Field(default=None, max_length=120)
    serial_number: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, min_length=2, max_length=120)
    location: str | None = Field(default=None, min_length=2, max_length=120)
    purchase_date: date | None = None
    warranty_expiry_date: date | None = None
    last_maintenance_date: date | None = None
    maintenance_due_date: date | None = None
    image_url: str | None = Field(default=None, max_length=300)
    usage_description: str | None = Field(default=None, max_length=400)
    status: EquipmentStatus | None = None


class ActiveAssignmentSummary(BaseModel):
    id: uuid.UUID
    target_type: EquipmentAssignmentTarget
    patient_id: uuid.UUID | None = None
    patient_code: str | None = None
    patient_name: str | None = None
    encounter_id: uuid.UUID | None = None
    target_department: str | None = None
    target_location: str | None = None
    assigned_by_name: str
    assigned_at: datetime
    expected_return_at: datetime | None = None
    notes: str | None = None


class EquipmentDeviceResponse(BaseModel):
    id: uuid.UUID
    equipment_code: str
    name: str
    category: str
    equipment_type: str
    manufacturer: str | None
    model_number: str | None
    serial_number: str | None
    department: str
    location: str
    purchase_date: date | None
    warranty_expiry_date: date | None
    last_maintenance_date: date | None = None
    maintenance_due_date: date | None
    maintenance_overdue: bool
    maintenance_status_label: str = "Up to Date"
    image_url: str | None = None
    usage_description: str | None = None
    total_quantity: int = 1
    available_quantity: int = 0
    in_use_quantity: int = 0
    maintenance_quantity: int = 0
    status: EquipmentStatus
    status_label: str
    active_assignment: ActiveAssignmentSummary | None = None
    is_synthetic: bool
    created_at: datetime
    updated_at: datetime


class EquipmentAssignRequest(BaseModel):
    target_type: EquipmentAssignmentTarget
    patient_id: uuid.UUID | None = None
    encounter_id: uuid.UUID | None = None
    target_department: str | None = Field(default=None, max_length=120)
    target_location: str | None = Field(default=None, max_length=120)
    expected_return_at: datetime | None = None
    notes: str | None = Field(default=None, max_length=400)


class EquipmentReturnRequest(BaseModel):
    return_notes: str | None = Field(default=None, max_length=400)


class EquipmentInspectionRequest(BaseModel):
    cleaning_confirmed: bool
    safety_check_confirmed: bool
    notes: str | None = Field(default=None, max_length=400)


class EquipmentAssignmentResponse(BaseModel):
    id: uuid.UUID
    device_id: uuid.UUID
    equipment_code: str
    equipment_name: str
    category: str
    target_type: EquipmentAssignmentTarget
    patient_id: uuid.UUID | None
    patient_code: str | None
    patient_name: str | None
    encounter_id: uuid.UUID | None
    target_department: str | None
    target_location: str | None
    assigned_by_name: str
    assigned_at: datetime
    expected_return_at: datetime | None
    notes: str | None
    status: EquipmentAssignmentStatus
    returned_at: datetime | None
    returned_by_name: str | None
    return_notes: str | None
    inspected_at: datetime | None
    inspected_by_name: str | None
    cleaning_confirmed: bool
    safety_check_confirmed: bool


class MaintenanceCreateRequest(BaseModel):
    device_id: uuid.UUID
    maintenance_type: MaintenanceType
    description: str = Field(min_length=4, max_length=500)
    technician_name: str = Field(min_length=2, max_length=120)
    scheduled_date: date | None = None
    mark_under_maintenance: bool = True


class MaintenanceUpdateRequest(BaseModel):
    status: MaintenanceStatus
    technician_name: str | None = Field(default=None, min_length=2, max_length=120)
    resolution_notes: str | None = Field(default=None, max_length=500)
    next_maintenance_due_date: date | None = None
    restore_available: bool = False


class MaintenanceRecordResponse(BaseModel):
    id: uuid.UUID
    device_id: uuid.UUID
    equipment_code: str
    equipment_name: str
    department: str
    maintenance_type: MaintenanceType
    maintenance_type_label: str
    description: str
    technician_name: str
    scheduled_date: date | None
    started_at: datetime | None
    completed_at: datetime | None
    status: MaintenanceStatus
    status_label: str
    resolution_notes: str | None
    reported_by_name: str
    created_at: datetime
    updated_at: datetime


class ConsumableCreateRequest(BaseModel):
    item_code: str = Field(min_length=2, max_length=40)
    name: str = Field(min_length=2, max_length=160)
    category: str = Field(min_length=2, max_length=80)
    unit: str = Field(default="units", min_length=1, max_length=40)
    available_quantity: int = Field(ge=0)
    minimum_stock_level: int = Field(ge=0)
    department: str = Field(min_length=2, max_length=120)
    expiry_date: date | None = None
    supplier_name: str | None = Field(default=None, max_length=160)
    supplier_contact: str | None = Field(default=None, max_length=120)


class ConsumableUpdateRequest(BaseModel):
    available_quantity: int | None = Field(default=None, ge=0)
    minimum_stock_level: int | None = Field(default=None, ge=0)
    expiry_date: date | None = None
    supplier_name: str | None = Field(default=None, max_length=160)
    supplier_contact: str | None = Field(default=None, max_length=120)


class ConsumableStockResponse(BaseModel):
    id: uuid.UUID
    item_code: str
    name: str
    category: str
    unit: str
    available_quantity: int
    minimum_stock_level: int
    department: str
    expiry_date: date | None
    supplier_name: str | None
    supplier_contact: str | None
    low_stock: bool
    expiring_soon: bool
    updated_at: datetime


class EquipmentAlertItem(BaseModel):
    id: str
    alert_type: str  # overdue_maintenance | low_stock | expiring_soon | pending_inspection
    severity: str  # critical | warning | info
    title: str
    message: str
    department: str
    reference_code: str
    due_date: date | None = None


class EquipmentAuditHistoryResponse(BaseModel):
    id: uuid.UUID
    device_id: uuid.UUID | None
    equipment_code: str
    equipment_name: str
    event_type: str
    previous_status: str | None
    new_status: str | None
    details: str
    staff_name: str
    created_at: datetime


class EquipmentDetailResponse(BaseModel):
    device: EquipmentDeviceResponse
    assignments: list[EquipmentAssignmentResponse]
    maintenance_records: list[MaintenanceRecordResponse]
    history: list[EquipmentAuditHistoryResponse]
