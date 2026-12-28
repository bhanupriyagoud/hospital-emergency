"""Shared domain enums for users, acuity tiers, and resource states."""

from enum import StrEnum


class HospitalRole(StrEnum):
    EMERGENCY_COORDINATOR = "emergency_coordinator"
    PHYSICIAN = "physician"
    TRIAGE_NURSE = "triage_nurse"
    AMBULANCE_DISPATCHER = "ambulance_dispatcher"
    SUPPLY_MANAGER = "supply_manager"
    ADMINISTRATOR = "administrator"
    PATIENT = "patient"


# Roles permitted via public self-registration.
# Administrator accounts require an authorized approval process.
SELF_REGISTERABLE_ROLES: frozenset[HospitalRole] = frozenset(
    {
        HospitalRole.EMERGENCY_COORDINATOR,
        HospitalRole.PHYSICIAN,
        HospitalRole.TRIAGE_NURSE,
        HospitalRole.AMBULANCE_DISPATCHER,
        HospitalRole.SUPPLY_MANAGER,
    }
)


class PriorityLevel(StrEnum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class CaseStatus(StrEnum):
    INCOMING_EMS = "incoming_ems"
    TRIAGED = "triaged"
    AWAITING_BED = "awaiting_bed"
    IN_TREATMENT = "in_treatment"
    DISCHARGED = "discharged"
    TRANSFERRED = "transferred"


class TransferDirection(StrEnum):
    INCOMING = "incoming"
    OUTGOING = "outgoing"


class TransferStatus(StrEnum):
    PENDING = "pending"
    IN_TRANSIT = "in_transit"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ActivityTone(StrEnum):
    CRITICAL = "critical"
    WARNING = "warning"
    SUCCESS = "success"
    INFO = "info"


class Gender(StrEnum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"
    PREFER_NOT_TO_SAY = "prefer_not_to_say"


class BedRequirement(StrEnum):
    UNDECIDED = "undecided"
    REQUIRED = "required"
    NOT_REQUIRED = "not_required"


class BedAllocationStatus(StrEnum):
    NONE = "none"
    NOT_REQUIRED = "not_required"
    AWAITING_BED = "awaiting_bed"
    HELD = "held"
    ASSIGNED = "assigned"
    RELEASED = "released"


class BedStatus(StrEnum):
    AVAILABLE = "available"
    HELD = "held"
    OCCUPIED = "occupied"
    MAINTENANCE = "maintenance"


class BedHoldStatus(StrEnum):
    ACTIVE = "active"
    CONFIRMED = "confirmed"
    RELEASED = "released"
    EXPIRED = "expired"


class WaitingListStatus(StrEnum):
    WAITING = "waiting"
    BED_AVAILABLE = "bed_available"
    ALLOCATED = "allocated"
    CANCELLED = "cancelled"


class EquipmentStatus(StrEnum):
    AVAILABLE = "available"
    IN_USE = "in_use"
    RESERVED = "reserved"
    UNDER_MAINTENANCE = "under_maintenance"
    PENDING_INSPECTION = "pending_inspection"
    UNAVAILABLE = "unavailable"


class EquipmentAssignmentTarget(StrEnum):
    PATIENT = "patient"
    DEPARTMENT = "department"
    LOCATION = "location"


class EquipmentAssignmentStatus(StrEnum):
    ACTIVE = "active"
    RETURNED = "returned"
    CANCELLED = "cancelled"


class MaintenanceType(StrEnum):
    PREVENTIVE = "preventive"
    FAULT_REPAIR = "fault_repair"
    CALIBRATION = "calibration"
    INSPECTION = "inspection"


class MaintenanceStatus(StrEnum):
    SCHEDULED = "scheduled"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class StaffApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class StaffAvailabilityStatus(StrEnum):
    ON_DUTY = "on_duty"
    AVAILABLE = "available"
    ON_BREAK = "on_break"
    OFF_DUTY = "off_duty"
    ON_LEAVE = "on_leave"
    UNAVAILABLE = "unavailable"


class EquipmentRequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    ASSIGNED = "assigned"
    RETURNED = "returned"
    CANCELLED = "cancelled"


class DocumentCategory(StrEnum):
    CHECKUP_REPORT = "checkup_report"
    PRESCRIPTION = "prescription"
    BLOOD_TEST = "blood_test"
    XRAY_SCAN = "xray_scan"
    MEDICAL_HISTORY = "medical_history"
    OTHER = "other"


class ResourceHoldStatus(StrEnum):
    REQUESTED = "requested"
    HELD = "held"
    CONFIRMED = "confirmed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class OutboxDeliveryStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    DELIVERED = "delivered"
    FAILED = "failed"
