"""End-to-end tests for Gallery availability, equipment request workflow, safe assign & condition return."""

import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.models import Base, User
from app.models.enums import (
    CaseStatus,
    EquipmentRequestStatus,
    EquipmentStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.schemas.auth import RegisterRequest
from app.schemas.equipment import EquipmentDeviceCreateRequest
from app.schemas.equipment_requests import (
    EquipmentConditionReturnPayload,
    EquipmentRequestAssignPayload,
    EquipmentRequestCreatePayload,
    EquipmentRequestReviewPayload,
)
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.auth import register_user
from app.services.equipment import create_device
from app.services.equipment_requests import (
    approve_equipment_request,
    assign_device_for_request,
    cancel_equipment_request,
    create_equipment_request,
    get_category_availability,
    list_equipment_requests,
    reject_equipment_request,
    return_device_with_condition,
)
from app.services.patient import register_patient_and_encounter


class EquipmentRequestWorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite:///:memory:",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.Session = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.Session()

        self.admin = User(
            staff_code="STF-ADM-1",
            username="admin_user",
            email="admin@hospital.local",
            full_name="Chief Admin",
            role=HospitalRole.ADMINISTRATOR,
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password("AdminPass!123"),
            is_active=True,
        )
        self.db.add(self.admin)
        self.db.commit()
        self.db.refresh(self.admin)

        self.staff = register_user(
            self.db,
            RegisterRequest(
                full_name="Dr. Ravi Menon",
                email="ravi@hospital.local",
                role=HospitalRole.PHYSICIAN,
                password="StrongPassword!123",
            ),
        )

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def test_complete_ventilator_request_approve_assign_return_workflow(self) -> None:
        # Step 1 & 2: Check empty state availability, allow pending request when 0 exist
        empty_avail = get_category_availability(self.db, "Ventilator")
        self.assertEqual(empty_avail.total_quantity, 0)
        self.assertEqual(empty_avail.available_quantity, 0)

        # Register 1 ventilator
        vent = create_device(
            self.db,
            EquipmentDeviceCreateRequest(
                equipment_code="VENT-G01",
                name="ICU Ventilator #1",
                category="Ventilators",
                equipment_type="Mechanical Ventilator",
                department="Intensive Care (ICU)",
                location="ICU Bay 1",
            ),
            self.admin,
        )
        avail = get_category_availability(self.db, "Ventilator")
        self.assertEqual(avail.total_quantity, 1)
        self.assertEqual(avail.available_quantity, 1)

        # Cannot request MORE than currently available
        with self.assertRaises(HTTPException) as too_many:
            create_equipment_request(
                self.db,
                EquipmentRequestCreatePayload(
                    category="Ventilator",
                    requested_quantity=3,
                    department="Intensive Care (ICU)",
                    purpose="Multi-patient surge",
                ),
                self.staff,
            )
        self.assertEqual(too_many.exception.status_code, 400)

        # Step 3: Register emergency patient & submit valid request for 1 Ventilator
        intake = register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name="Suresh Rao",
                age=55,
                gender=Gender.MALE,
                contact_number="9876543210",
                address="45 MG Road, Pune",
                department="Intensive Care (ICU)",
                triage_priority=PriorityLevel.P1,
                status=CaseStatus.TRIAGED,
            ),
            self.staff,
        )
        req = create_equipment_request(
            self.db,
            EquipmentRequestCreatePayload(
                category="Ventilator",
                requested_quantity=1,
                department="Intensive Care (ICU)",
                patient_code=intake.patient.patient_code,
                purpose="Emergency respiratory support",
            ),
            self.staff,
        )
        self.assertEqual(req.status, EquipmentRequestStatus.PENDING)
        self.assertEqual(len(list_equipment_requests(self.db, self.staff, mine_only=True)), 1)

        # Step 4: Admin approves request
        approved = approve_equipment_request(
            self.db,
            req.id,
            EquipmentRequestReviewPayload(notes="Cleared for ICU Bay 1"),
            self.admin,
        )
        self.assertEqual(approved.status, EquipmentRequestStatus.APPROVED)

        # Step 5: Assign ventilator to patient -> availability decreases to 0
        assigned = assign_device_for_request(
            self.db,
            req.id,
            EquipmentRequestAssignPayload(device_id=vent.id),
            self.staff,
        )
        self.assertEqual(assigned.status, EquipmentRequestStatus.ASSIGNED)
        self.assertEqual(assigned.assigned_device_codes, "VENT-G01")

        # Step 6: Availability decreases & duplicate assign is blocked (409)
        after_assign = get_category_availability(self.db, "Ventilator")
        self.assertEqual(after_assign.available_quantity, 0)
        self.assertEqual(after_assign.in_use_quantity, 1)

        req2 = create_equipment_request(
            self.db,
            EquipmentRequestCreatePayload(
                category="Ventilator",
                requested_quantity=1,
                department="Emergency Dept (ED)",
                purpose="Standby request while unavailable",
            ),
            self.staff,
        )
        self.assertEqual(req2.status, EquipmentRequestStatus.PENDING)
        approve_equipment_request(self.db, req2.id, EquipmentRequestReviewPayload(), self.admin)
        with self.assertRaises(HTTPException) as conflict:
            assign_device_for_request(
                self.db,
                req2.id,
                EquipmentRequestAssignPayload(device_id=vent.id),
                self.admin,
            )
        self.assertEqual(conflict.exception.status_code, 409)

        # Step 7 & 8: Return in GOOD condition -> Available & request status RETURNED
        ret = return_device_with_condition(
            self.db,
            vent.id,
            EquipmentConditionReturnPayload(condition="good", return_notes="Clean and ready"),
            self.staff,
        )
        self.assertEqual(ret["status"], EquipmentStatus.AVAILABLE.value)

        after_return = get_category_availability(self.db, "Ventilator")
        self.assertEqual(after_return.available_quantity, 1)
        self.assertEqual(after_return.in_use_quantity, 0)

        reqs_all = list_equipment_requests(self.db, self.admin)
        r1 = next(x for x in reqs_all if x.id == req.id)
        self.assertEqual(r1.status, EquipmentRequestStatus.RETURNED)

        # Damaged return marks device UNDER_MAINTENANCE
        assign_device_for_request(
            self.db, req2.id, EquipmentRequestAssignPayload(device_id=vent.id), self.admin
        )
        dmg = return_device_with_condition(
            self.db,
            vent.id,
            EquipmentConditionReturnPayload(condition="damaged", return_notes="Valve leak"),
            self.admin,
        )
        self.assertEqual(dmg["status"], EquipmentStatus.UNDER_MAINTENANCE.value)

        # Cancel & reject checks
        req3 = create_equipment_request(
            self.db,
            EquipmentRequestCreatePayload(
                category="Ventilator", requested_quantity=1, department="ED", purpose="Backup"
            ),
            self.staff,
        )
        self.assertEqual(cancel_equipment_request(self.db, req3.id, self.staff).status, EquipmentRequestStatus.CANCELLED)

        req4 = create_equipment_request(
            self.db,
            EquipmentRequestCreatePayload(
                category="Ventilator", requested_quantity=1, department="ED", purpose="Low priority"
            ),
            self.staff,
        )
        self.assertEqual(
            reject_equipment_request(self.db, req4.id, EquipmentRequestReviewPayload(notes="Not needed"), self.admin).status,
            EquipmentRequestStatus.REJECTED,
        )
