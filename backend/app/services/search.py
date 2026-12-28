"""Case-insensitive partial search across PostgreSQL operational records."""

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.models.operations import EmergencyCase
from app.models.patient import Encounter, Patient
from app.models.user import User
from app.schemas.search import SearchResponse, SearchResultItem
from app.services.patient import ENCOUNTER_STATUS_LABELS, get_scoped_department, priority_rank_expr


def search_records(
    db: Session,
    *,
    query: str,
    limit: int = 12,
    actor: User | None = None,
) -> SearchResponse:
    """Search real Encounters, Patients, and EmergencyCases with department scoping (MED-10)."""
    cleaned = query.strip()
    if not cleaned:
        return SearchResponse(query="", results=[], total=0)

    scoped_dept = get_scoped_department(actor)
    pattern = f"%{cleaned}%"
    results: list[SearchResultItem] = []
    seen_patient_ids: set[object] = set()

    # 1. Encounters joined with Patient (covers all statuses)
    enc_stmt = (
        select(Encounter)
        .join(Patient, Encounter.patient_id == Patient.id)
        .options(joinedload(Encounter.patient))
        .where(
            or_(
                Encounter.encounter_code.ilike(pattern),
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
                Encounter.department.ilike(pattern),
                Encounter.chief_complaint.ilike(pattern),
            )
        )
    )
    if scoped_dept:
        enc_stmt = enc_stmt.where(func.lower(Encounter.department) == scoped_dept)
    encounter_rows = (
        db.execute(
            enc_stmt.order_by(
                priority_rank_expr(Encounter.triage_priority),
                Encounter.arrived_at.asc(),
                Encounter.encounter_code.asc(),
                Encounter.id.asc(),
            ).limit(limit)
        )
        .scalars()
        .unique()
        .all()
    )

    for enc in encounter_rows:
        seen_patient_ids.add(enc.patient_id)
        results.append(
            SearchResultItem(
                type="encounter",
                id=enc.id,
                primary_code=enc.encounter_code,
                secondary_code=enc.patient.patient_code,
                title=enc.patient.full_name,
                subtitle=enc.chief_complaint or f"Encounter in {enc.department}",
                department_or_zone=enc.department,
                priority=enc.triage_priority,
                status=ENCOUNTER_STATUS_LABELS.get(enc.status, enc.status.value),
                timestamp=enc.arrived_at,
                age=enc.patient.age,
                gender=enc.patient.gender,
                contact_number=enc.patient.contact_number,
                address=enc.patient.address,
                chief_complaint=enc.chief_complaint,
                is_synthetic=enc.is_synthetic_seed or enc.patient.is_synthetic_seed,
            )
        )

    # 2. Matching Patients not already shown through an encounter
    remaining = max(0, limit - len(results))
    if remaining > 0 and not scoped_dept:
        patient_stmt = select(Patient).where(
            or_(
                Patient.patient_code.ilike(pattern),
                Patient.full_name.ilike(pattern),
            )
        )
        if seen_patient_ids:
            patient_stmt = patient_stmt.where(Patient.id.not_in(seen_patient_ids))
        patient_rows = (
            db.execute(patient_stmt.order_by(desc(Patient.registered_at)).limit(remaining))
            .scalars()
            .all()
        )
        for pat in patient_rows:
            results.append(
                SearchResultItem(
                    type="patient",
                    id=pat.id,
                    primary_code=pat.patient_code,
                    title=pat.full_name,
                    subtitle="Registered patient record",
                    department_or_zone="Registration",
                    timestamp=pat.registered_at,
                    age=pat.age,
                    gender=pat.gender,
                    contact_number=pat.contact_number,
                    address=pat.address,
                    is_synthetic=pat.is_synthetic_seed,
                )
            )

    # 3. Matching legacy EmergencyCase records (supports case_code and zone)
    remaining = max(0, limit - len(results))
    if remaining > 0:
        case_stmt = select(EmergencyCase).where(
            or_(
                EmergencyCase.case_code.ilike(pattern),
                EmergencyCase.zone.ilike(pattern),
                EmergencyCase.complaint.ilike(pattern),
                EmergencyCase.assigned_role.ilike(pattern),
            )
        )
        if scoped_dept:
            case_stmt = case_stmt.where(func.lower(EmergencyCase.zone) == scoped_dept)
        case_rows = (
            db.execute(
                case_stmt.order_by(
                    priority_rank_expr(EmergencyCase.priority),
                    EmergencyCase.arrived_at.asc(),
                    EmergencyCase.case_code.asc(),
                    EmergencyCase.id.asc(),
                ).limit(remaining)
            )
            .scalars()
            .all()
        )
        for case in case_rows:
            results.append(
                SearchResultItem(
                    type="case",
                    id=case.id,
                    primary_code=case.case_code,
                    title=case.complaint,
                    subtitle=f"Assigned: {case.assigned_role}",
                    department_or_zone=case.zone,
                    priority=case.priority,
                    status=ENCOUNTER_STATUS_LABELS.get(case.status, case.status.value),
                    timestamp=case.arrived_at,
                    chief_complaint=case.complaint,
                    is_synthetic=case.is_synthetic_seed,
                )
            )

    return SearchResponse(query=cleaned, results=results, total=len(results))
