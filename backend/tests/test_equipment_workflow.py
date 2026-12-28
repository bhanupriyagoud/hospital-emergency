"""End-to-end tests for Medical Equipment Management, assignments, maintenance, alerts & history."""

from datetime import date, timedelta
import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import Base
from app.models.enums import (
    CaseStatus,
    EquipmentAssignmentTarget,
    EquipmentStatus,
    Gender,
    HospitalRole,
    MaintenanceStatus,
    MaintenanceType,
    PriorityLevel,
)
from app.schemas.auth import RegisterRequest
from app.schemas.equipment import (
    ConsumableCreateRequest,
    EquipmentAssignRequest,
    EquipmentCategoryCreateRequest,
    EquipmentDeviceCreateRequest,
    EquipmentDeviceUpdateRequest,
    EquipmentInspectionRequest,
    EquipmentReturnRequest,
    MaintenanceCreateRequest,
    MaintenanceUpdateRequest,
)
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.auth import register_user
from app.services.dashboard import get_dashboard_summary
from app.services.equipment import (
    assign_device,
    clear_inspection,
    create_category,
    create_consumable,
    create_device,
    create_maintenance_record,
    get_equipment_summary,
    list_audit_history,
    list_categories,
    list_devices,
    list_equipment_alerts,
    return_device,
    seed_sample_equipment_if_empty,
    update_device,
    update_maintenance_record,
)
from app.services.patient import register_patient_and_encounter


class EquipmentWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.Session()
        self.staff = register_user(
            self.db,
            RegisterRequest(
                full_name="Dr. Anita Rao",
                email="anita.rao@hospital.local",
                role=HospitalRole.EMERGENCY_COORDINATOR,
                password="StrongPassword!123",
            ),
        )

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _register_patient(self, name: str, required_equipment: str | None = None):
        return register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name=name,
                age=48,
                gender=Gender.FEMALE,
                contact_number="9876543210",
                address="12 Station Road, Pune",
                department="Intensive Care (ICU)",
                triage_priority=PriorityLevel.P1,
                status=CaseStatus.TRIAGED,
                chief_complaint="Respiratory distress",
                required_equipment=required_equipment,
            ),
            self.staff,
        )

    def test_register_assign_return_inspect_and_history_lifecycle(self) -> None:
        cats = list_categories(self.db)
        self.assertGreaterEqual(len(cats), 10)
        custom = create_category(
            self.db, EquipmentCategoryCreateRequest(name="Portable Ultrasound"), self.staff
        )
        self.assertEqual(custom.name, "Portable Ultrasound")

        device = create_device(
            self.db,
            EquipmentDeviceCreateRequest(
                equipment_code="vent-101",
                name="ICU Ventilator Pro",
                category="Ventilators",
                equipment_type="Mechanical Ventilator",
                manufacturer="Drager",
                model_number="Evita V600",
                serial_number="SN-101",
                department="Intensive Care (ICU)",
                location="ICU Bay 1",
                maintenance_due_date=date.today() + timedelta(days=60),
            ),
            self.staff,
        )
        self.assertEqual(device.equipment_code, "VENT-101")
        self.assertEqual(device.status, EquipmentStatus.AVAILABLE)
        self.assertEqual(device.image_url, "/images/equipment/ventilator.jpg")
        self.assertIsNotNone(device.usage_description)
        self.assertEqual(device.total_quantity, 1)
        self.assertEqual(device.available_quantity, 1)
        self.assertEqual(device.in_use_quantity, 0)

        # Duplicate equipment ID rejected
        with self.assertRaises(HTTPException) as dup:
            create_device(
                self.db,
                EquipmentDeviceCreateRequest(
                    equipment_code="VENT-101",
                    name="Duplicate",
                    category="Ventilators",
                    equipment_type="Mechanical",
                    department="ICU",
                    location="Bay 2",
                ),
                self.staff,
            )
        self.assertEqual(dup.exception.status_code, 409)

        # Register patient requesting Ventilators
        intake = self._register_patient("Meera Joshi", required_equipment="Ventilators")
        self.assertEqual(intake.encounter.required_equipment, "Ventilators")

        # Assign device to patient
        assignment = assign_device(
            self.db,
            device.id,
            EquipmentAssignRequest(
                target_type=EquipmentAssignmentTarget.PATIENT,
                encounter_id=intake.encounter.id,
                notes="Respiratory support initiated",
            ),
            self.staff,
        )
        self.assertEqual(assignment.patient_code, intake.patient.patient_code)

        # Verify In Use & dashboard live summary
        refreshed = list_devices(self.db, query="VENT-101")[0]
        self.assertEqual(refreshed.status, EquipmentStatus.IN_USE)
        dash = get_dashboard_summary(self.db)
        self.assertEqual(dash.equipment[0].in_use, 1)

        # Prevent duplicate simultaneous assignment
        with self.assertRaises(HTTPException) as overlap:
            assign_device(
                self.db,
                device.id,
                EquipmentAssignRequest(
                    target_type=EquipmentAssignmentTarget.DEPARTMENT,
                    target_department="Emergency Dept (ED)",
                ),
                self.staff,
            )
        self.assertEqual(overlap.exception.status_code, 409)

        # Cannot skip return/inspection via PATCH status
        with self.assertRaises(HTTPException) as bypass:
            update_device(
                self.db,
                device.id,
                EquipmentDeviceUpdateRequest(status=EquipmentStatus.AVAILABLE),
                self.staff,
            )
        self.assertEqual(bypass.exception.status_code, 400)

        # Return moves to PENDING_INSPECTION
        returned = return_device(
            self.db,
            device.id,
            EquipmentReturnRequest(return_notes="Sent to biomedical room"),
            self.staff,
        )
        self.assertEqual(returned.status, EquipmentStatus.PENDING_INSPECTION)

        # Cannot clear inspection unless both checks are confirmed
        with self.assertRaises(HTTPException) as incomplete:
            clear_inspection(
                self.db,
                device.id,
                EquipmentInspectionRequest(
                    cleaning_confirmed=True,
                    safety_check_confirmed=False,
                ),
                self.staff,
            )
        self.assertEqual(incomplete.exception.status_code, 400)

        # Full inspection clearance restores AVAILABLE
        cleared = clear_inspection(
            self.db,
            device.id,
            EquipmentInspectionRequest(
                cleaning_confirmed=True,
                safety_check_confirmed=True,
                notes="Passed leak test",
            ),
            self.staff,
        )
        self.assertEqual(cleared.status, EquipmentStatus.AVAILABLE)

        history = list_audit_history(self.db, query="VENT-101")
        event_types = {h.event_type for h in history}
        self.assertTrue({"registered", "assigned", "returned", "inspected"}.issubset(event_types))

    def test_maintenance_blocks_assignment_and_alerts_work(self) -> None:
        device = create_device(
            self.db,
            EquipmentDeviceCreateRequest(
                equipment_code="MON-001",
                name="Monitor 1",
                category="Patient Monitors",
                equipment_type="Vital Monitor",
                department="Emergency Dept (ED)",
                location="ED Bay 3",
                maintenance_due_date=date.today() - timedelta(days=5),
            ),
            self.staff,
        )
        # Overdue maintenance alert before servicing
        alerts_before = list_equipment_alerts(self.db)
        self.assertTrue(any(a.alert_type == "overdue_maintenance" for a in alerts_before))

        # Put under maintenance
        rec = create_maintenance_record(
            self.db,
            MaintenanceCreateRequest(
                device_id=device.id,
                maintenance_type=MaintenanceType.FAULT_REPAIR,
                description="SpO2 sensor intermittent",
                technician_name="Biomed Tech 1",
                mark_under_maintenance=True,
            ),
            self.staff,
        )
        self.assertEqual(rec.status, MaintenanceStatus.IN_PROGRESS)

        # Assignment MUST be blocked during maintenance
        with self.assertRaises(HTTPException) as blocked:
            assign_device(
                self.db,
                device.id,
                EquipmentAssignRequest(
                    target_type=EquipmentAssignmentTarget.LOCATION,
                    target_location="Trauma Bay 2",
                ),
                self.staff,
            )
        self.assertEqual(blocked.exception.status_code, 409)

        # Complete maintenance and restore available
        done = update_maintenance_record(
            self.db,
            rec.id,
            MaintenanceUpdateRequest(
                status=MaintenanceStatus.COMPLETED,
                resolution_notes="Replaced SpO2 cable",
                next_maintenance_due_date=date.today() + timedelta(days=90),
                restore_available=True,
            ),
            self.staff,
        )
        self.assertEqual(done.status, MaintenanceStatus.COMPLETED)
        updated_dev = list_devices(self.db)[0]
        self.assertEqual(updated_dev.status, EquipmentStatus.AVAILABLE)
        self.assertEqual(updated_dev.last_maintenance_date, date.today())

        # Low-stock & expiry alerts on consumables
        create_consumable(
            self.db,
            ConsumableCreateRequest(
                item_code="O2-MASK-LOW",
                name="O2 Masks",
                category="Oxygen Supplies",
                unit="masks",
                available_quantity=5,
                minimum_stock_level=20,
                department="Emergency Dept (ED)",
                expiry_date=date.today() + timedelta(days=10),
                supplier_name="Test Supplier",
            ),
            self.staff,
        )
        alerts_after = list_equipment_alerts(self.db)
        types = {a.alert_type for a in alerts_after}
        self.assertIn("low_stock", types)
        self.assertIn("expiring_soon", types)

    def test_idempotent_sample_seed_counts(self) -> None:
        first = seed_sample_equipment_if_empty(self.db, self.staff)
        # 5+10+15+10+4+5+3+10+10 = 72 reusable devices
        self.assertEqual(first["devices_created"], 72)
        second = seed_sample_equipment_if_empty(self.db, self.staff)
        self.assertEqual(second["devices_created"], 0)
        summary = get_equipment_summary(self.db)
        self.assertEqual(summary.total_equipment, 72)
        self.assertEqual(summary.available_equipment, 72)
        self.assertGreaterEqual(summary.overdue_maintenance_count, 1)
