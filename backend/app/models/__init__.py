"""SQLAlchemy ORM models package.

Importing all models here ensures Alembic autogenerate discovers every table
attached to `Base.metadata`.
"""

from app.db.base import Base
from app.models.bed import (
    Bed,
    BedAllocationHistory,
    BedHold,
    BedWaitingListEntry,
)
from app.models.document import PatientDocument
from app.models.equipment import (
    ConsumableStockItem,
    EquipmentAssignment,
    EquipmentAuditHistory,
    EquipmentCategory,
    EquipmentDevice,
    EquipmentMaintenanceRecord,
    EquipmentRequest,
)
from app.models.governance import PriorityChangeRecord, SupervisorOverrideAudit
from app.models.operations import (
    Department,
    EmergencyCase,
    EquipmentItem,
    OperationalActivity,
    PatientTransfer,
    StaffGroup,
)
from app.models.outbox import OutboxEvent, ProcessedEvent
from app.models.patient import Encounter, Patient
from app.models.resource_bundle import ResourceBundle, ResourceBundleItem
from app.models.role_permission import RolePermission
from app.models.user import AuthSession, User

__all__ = [
    "AuthSession",
    "Base",
    "Bed",
    "BedAllocationHistory",
    "BedHold",
    "BedWaitingListEntry",
    "ConsumableStockItem",
    "Department",
    "EmergencyCase",
    "Encounter",
    "EquipmentAssignment",
    "EquipmentAuditHistory",
    "EquipmentCategory",
    "EquipmentDevice",
    "EquipmentItem",
    "EquipmentMaintenanceRecord",
    "EquipmentRequest",
    "OperationalActivity",
    "OutboxEvent",
    "Patient",
    "PatientDocument",
    "PatientTransfer",
    "PriorityChangeRecord",
    "ProcessedEvent",
    "ResourceBundle",
    "ResourceBundleItem",
    "RolePermission",
    "StaffGroup",
    "SupervisorOverrideAudit",
    "User",
]
