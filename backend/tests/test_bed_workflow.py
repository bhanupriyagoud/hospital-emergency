"""End-to-end tests for full Bed Management: departments, beds, waiting list, discharge & transfer."""

from datetime import datetime, timedelta, timezone
import unittest

from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.models import (
    Base,
    Bed,
    BedAllocationHistory,
    BedHold,
    BedWaitingListEntry,
    OperationalActivity,
    PatientTransfer,
)
from app.models.enums import (
    BedAllocationStatus,
    BedHoldStatus,
    BedRequirement,
    BedStatus,
    CaseStatus,
    Gender,
    HospitalRole,
    PriorityLevel,
    WaitingListStatus,
)
from app.schemas.auth import RegisterRequest
from app.schemas.bed import (
    BedCreateRequest,
    BedHoldCreateRequest,
    BedStatusUpdateRequest,
    DepartmentCreateRequest,
    DischargeRequest,
    TransferBedRequest,
)
from app.schemas.patient import PatientEncounterCreateRequest
from app.services.auth import register_user
from app.services.beds import (
    confirm_bed_hold,
    create_bed,
    create_department,
    discharge_encounter,
    get_bed_summary,
    list_allocation_history,
    list_departments_with_occupancy,
    list_waiting_list,
    mark_bed_not_required,
    place_bed_hold,
    release_bed,
    request_bed_availability,
    seed_sample_beds_if_empty,
    transfer_encounter_bed,
    update_bed_status,
)
from app.services.dashboard import get_dashboard_summary
from app.services.patient import register_patient_and_encounter


class BedAllocationWorkflowTests(unittest.TestCase):
    """Verify Scenarios 1-4: allocate, waiting list, discharge+notify, transfer, and concurrency."""

    def setUp(self) -> None:
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        Base.metadata.create_all(self.engine)
        self.SessionLocal = sessionmaker(bind=self.engine, expire_on_commit=False)
        self.db: Session = self.SessionLocal()

        self.coord = register_user(
            self.db,
            RegisterRequest(
                full_name="Coord User",
                email="bedcoord@hospital.org",
                role=HospitalRole.EMERGENCY_COORDINATOR,
                password="StrongPassword1",
            ),
        )

    def tearDown(self) -> None:
        self.db.close()
        self.engine.dispose()

    def _register_encounter(
        self,
        name: str,
        dept: str = "Intensive Care Unit (ICU)",
        priority: PriorityLevel = PriorityLevel.P2,
    ):
        return register_patient_and_encounter(
            self.db,
            PatientEncounterCreateRequest(
                full_name=name,
                age=36,
                gender=Gender.FEMALE,
                contact_number="9876543210",
                address="10 Hospital Road",
                department=dept,
                triage_priority=priority,
                status=CaseStatus.TRIAGED,
            ),
            actor=self.coord,
        )

    def test_no_bed_required_keeps_encounter_in_queue(self) -> None:
        created = self._register_encounter("Ananya Rao", dept="Emergency Department (ED)")
        self.assertEqual(created.encounter.bed_requirement, BedRequirement.UNDECIDED)

        res = mark_bed_not_required(self.db, created.encounter.id, self.coord)
        self.assertEqual(res.bed_requirement, BedRequirement.NOT_REQUIRED)
        self.assertEqual(res.bed_allocation_status, BedAllocationStatus.NOT_REQUIRED)

        summary = get_dashboard_summary(self.db)
        self.assertEqual(summary.kpis.active_cases, 1)
        self.assertEqual(summary.kpis.patients_no_bed_required, 1)

    def test_scenarios_1_2_3_allocate_waitlist_discharge_notify(self) -> None:
        create_department(
            self.db,
            DepartmentCreateRequest(code="ICU", name="Intensive Care Unit (ICU)"),
            actor=self.coord,
        )
        icu_bed = create_bed(
            self.db,
            BedCreateRequest(
                bed_code="ICU-201",
                department="Intensive Care Unit (ICU)",
                bed_category="Critical Care",
                bed_type="Ventilator ICU",
                floor_or_ward="Floor 2",
            ),
            actor=self.coord,
        )

        # Scenario 1: Register P1 patient -> hold -> confirm -> occupied
        p1 = self._register_encounter("Patient One", priority=PriorityLevel.P1).encounter
        check1 = request_bed_availability(self.db, p1.id, self.coord)
        self.assertEqual(len(check1.available_beds), 1)

        hold1 = place_bed_hold(
            self.db, p1.id, BedHoldCreateRequest(bed_id=icu_bed.id, hold_minutes=10), self.coord
        )
        self.assertEqual(hold1.status, BedHoldStatus.ACTIVE)

        # Concurrent overlapping hold rejected with 409
        p2 = self._register_encounter("Patient Two", priority=PriorityLevel.P3).encounter
        with self.assertRaises(HTTPException) as conflict_ctx:
            place_bed_hold(
                self.db, p2.id, BedHoldCreateRequest(bed_id=icu_bed.id, hold_minutes=10), self.coord
            )
        self.assertEqual(conflict_ctx.exception.status_code, 409)

        confirm_bed_hold(self.db, hold1.id, self.coord)
        self.assertEqual(get_bed_summary(self.db).occupied_beds, 1)

        # Scenario 2: No suitable ICU bed -> P3 and P1 patients auto-added to Waiting List
        wait_p3 = request_bed_availability(self.db, p2.id, self.coord)
        self.assertEqual(wait_p3.bed_allocation_status, BedAllocationStatus.AWAITING_BED)
        self.assertIsNotNone(wait_p3.waiting_list_entry)

        p3 = self._register_encounter("Patient Three", priority=PriorityLevel.P1).encounter
        request_bed_availability(self.db, p3.id, self.coord)

        # Waiting list prioritizes P1 ahead of earlier-registered P3!
        wl = list_waiting_list(self.db)
        self.assertEqual(wl[0].patient_name, "Patient Three")
        self.assertEqual(wl[0].queue_position, 1)
        self.assertEqual(wl[1].patient_name, "Patient Two")
        self.assertEqual(wl[1].queue_position, 2)

        # Scenario 3: Discharge requires cleaning confirmation -> releases bed & notifies waiting list
        with self.assertRaises(HTTPException) as clean_ctx:
            discharge_encounter(self.db, p1.id, DischargeRequest(cleaning_confirmed=False), self.coord)
        self.assertEqual(clean_ctx.exception.status_code, 400)

        discharged = discharge_encounter(
            self.db, p1.id, DischargeRequest(cleaning_confirmed=True), self.coord
        )
        self.assertEqual(discharged.released_bed_code, "ICU-201")
        self.assertEqual(len(discharged.eligible_waiting_patients), 2)
        self.assertEqual(
            discharged.eligible_waiting_patients[0].status, WaitingListStatus.BED_AVAILABLE
        )

        # Assign freed bed to highest-priority waiting patient -> status becomes ALLOCATED
        hold2 = place_bed_hold(
            self.db, p3.id, BedHoldCreateRequest(bed_id=icu_bed.id, hold_minutes=10), self.coord
        )
        confirm_bed_hold(self.db, hold2.id, self.coord)
        updated_wait = self.db.execute(
            select(BedWaitingListEntry).where(BedWaitingListEntry.encounter_id == p3.id)
        ).scalar_one()
        self.assertEqual(updated_wait.status, WaitingListStatus.ALLOCATED)

    def test_scenario_4_transfer_icu_to_general_ward_and_history(self) -> None:
        create_department(self.db, DepartmentCreateRequest(code="ICU", name="Intensive Care Unit (ICU)"), self.coord)
        create_department(self.db, DepartmentCreateRequest(code="GEN", name="General Ward"), self.coord)

        icu_bed = create_bed(
            self.db,
            BedCreateRequest(bed_code="ICU-1", department="Intensive Care Unit (ICU)"),
            self.coord,
        )
        gen_bed = create_bed(
            self.db,
            BedCreateRequest(bed_code="GEN-1", department="General Ward"),
            self.coord,
        )

        enc = self._register_encounter("Transfer Patient", dept="Intensive Care Unit (ICU)").encounter
        h = place_bed_hold(self.db, enc.id, BedHoldCreateRequest(bed_id=icu_bed.id), self.coord)
        confirm_bed_hold(self.db, h.id, self.coord)

        tr = transfer_encounter_bed(
            self.db, enc.id, TransferBedRequest(destination_bed_id=gen_bed.id), self.coord
        )
        self.assertEqual(tr.previous_bed_code, "ICU-1")
        self.assertEqual(tr.new_bed_code, "GEN-1")

        # ICU bed available again, GEN bed occupied
        icu_row = self.db.execute(select(Bed).where(Bed.id == icu_bed.id)).scalar_one()
        gen_row = self.db.execute(select(Bed).where(Bed.id == gen_bed.id)).scalar_one()
        self.assertEqual(icu_row.status, BedStatus.AVAILABLE)
        self.assertEqual(gen_row.status, BedStatus.OCCUPIED)

        # Transfer history & allocation audit recorded
        self.assertEqual(len(self.db.execute(select(PatientTransfer)).all()), 1)
        history = list_allocation_history(self.db)
        self.assertTrue(any(h.action == "transferred" and h.previous_bed_code == "ICU-1" and h.new_bed_code == "GEN-1" for h in history))

        # Department occupancy matches dynamically
        depts = {d.code: d for d in list_departments_with_occupancy(self.db)}
        self.assertEqual(depts["ICU"].occupied_beds, 0)
        self.assertEqual(depts["ICU"].available_beds, 1)
        self.assertEqual(depts["GEN"].occupied_beds, 1)
        self.assertEqual(depts["GEN"].occupancy_percentage, 100.0)

    def test_sample_seed_idempotent_maintenance_and_expiry(self) -> None:
        first = seed_sample_beds_if_empty(self.db, self.coord)
        self.assertGreater(first["beds_added"], 0)
        second = seed_sample_beds_if_empty(self.db, self.coord)
        self.assertEqual(second["beds_added"], 0)

        bed = self.db.execute(select(Bed)).scalars().first()
        assert bed is not None
        maint = update_bed_status(
            self.db, bed.id, BedStatusUpdateRequest(status=BedStatus.MAINTENANCE), self.coord
        )
        self.assertEqual(maint.status, BedStatus.MAINTENANCE)
        update_bed_status(
            self.db, bed.id, BedStatusUpdateRequest(status=BedStatus.AVAILABLE), self.coord
        )

        # Expired hold cannot be confirmed
        enc = self._register_encounter("Late Patient", dept=bed.department).encounter
        hold = place_bed_hold(self.db, enc.id, BedHoldCreateRequest(bed_id=bed.id), self.coord)
        hold_row = self.db.execute(select(BedHold).where(BedHold.id == hold.id)).scalar_one()
        hold_row.expires_at = datetime.now(timezone.utc) - timedelta(seconds=10)
        self.db.commit()
        with self.assertRaises(HTTPException) as exp_ctx:
            confirm_bed_hold(self.db, hold.id, self.coord)
        self.assertEqual(exp_ctx.exception.status_code, 409)

        # Release check & audit integrity
        released = release_bed(self.db, bed.id, self.coord)
        self.assertEqual(released.status, BedStatus.AVAILABLE)
        self.assertGreater(len(self.db.execute(select(OperationalActivity)).all()), 0)
        self.assertGreater(len(self.db.execute(select(BedAllocationHistory)).all()), 0)


if __name__ == "__main__":
    unittest.main()
