"""Transaction-safe service layer for medical equipment, assignments, maintenance, consumables & audit."""

from datetime import date, datetime, timedelta, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import desc, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.enums import (
    ActivityTone,
    EquipmentAssignmentStatus,
    EquipmentAssignmentTarget,
    EquipmentStatus,
    MaintenanceStatus,
    MaintenanceType,
)
from app.models.equipment import (
    ConsumableStockItem,
    EquipmentAssignment,
    EquipmentAuditHistory,
    EquipmentCategory,
    EquipmentDevice,
    EquipmentMaintenanceRecord,
)
from app.models.operations import Department, OperationalActivity
from app.models.patient import Encounter, Patient
from app.models.user import User
from app.schemas.equipment import (
    ActiveAssignmentSummary,
    ConsumableCreateRequest,
    ConsumableStockResponse,
    ConsumableUpdateRequest,
    EquipmentAlertItem,
    EquipmentAssignRequest,
    EquipmentAssignmentResponse,
    EquipmentAuditHistoryResponse,
    EquipmentCategoryCreateRequest,
    EquipmentCategoryResponse,
    EquipmentDetailResponse,
    EquipmentDeviceCreateRequest,
    EquipmentDeviceResponse,
    EquipmentDeviceUpdateRequest,
    EquipmentInspectionRequest,
    EquipmentReturnRequest,
    EquipmentSummaryResponse,
    MaintenanceCreateRequest,
    MaintenanceRecordResponse,
    MaintenanceUpdateRequest,
)
from app.services.auth import ROLE_LABELS

DEFAULT_CATEGORIES: tuple[tuple[str, str, str, str], ...] = (
    (
        "Ventilators",
        "Mechanical and portable respiratory support units",
        "/images/equipment/ventilator.jpg",
        "Provides mechanical respiratory support and controlled oxygen delivery for critically ill patients in ICU and Emergency bays.",
    ),
    (
        "Cardiac Monitors",
        "Multi-parameter cardiac and vital signs monitoring systems",
        "/images/equipment/cardiac-monitor.jpg",
        "Continuously tracks ECG, heart rate, SpO2, blood pressure, and respiratory waveforms at bedside.",
    ),
    (
        "Defibrillators",
        "Automated and manual cardiac defibrillators",
        "/images/equipment/defibrillator.jpg",
        "Delivers controlled electrical shocks during cardiac resuscitation and emergency arrhythmia management.",
    ),
    (
        "ECG Machines",
        "12-lead electrocardiogram diagnostic units",
        "/images/equipment/ecg-machine.jpg",
        "Records diagnostic 12-lead electrocardiograms to assess heart rhythm and detect acute cardiac events.",
    ),
    (
        "Oxygen Cylinders",
        "Reusable medical oxygen cylinders and regulators",
        "/images/equipment/oxygen-cylinder.jpg",
        "Supplies portable supplemental oxygen for triage, stabilization, and intra-hospital patient transport.",
    ),
    (
        "Infusion Pumps",
        "Volumetric and syringe IV infusion pumps",
        "/images/equipment/infusion-pump.jpg",
        "Delivers precise, programmable intravenous fluids, antibiotics, and critical-care medications.",
    ),
    (
        "Suction Machines",
        "Portable and wall-mounted suction apparatus",
        "/images/equipment/suction-machine.jpg",
        "Clears airway secretions and fluids rapidly during emergency intubation, trauma, and resuscitation.",
    ),
    (
        "Patient Stretchers",
        "Emergency transport gurneys and trauma stretchers",
        "/images/equipment/patient-stretcher.jpg",
        "Supports safe rapid transport and stabilization of emergency patients across triage, imaging, and wards.",
    ),
    (
        "Wheelchairs",
        "Standard and bariatric patient transport wheelchairs",
        "/images/equipment/wheelchair.jpg",
        "Assists mobility-limited patients moving safely between emergency intake, clinics, and inpatient units.",
    ),
    (
        "Portable Ultrasound Machines",
        "Point-of-care mobile diagnostic ultrasound systems",
        "/images/equipment/portable-ultrasound.jpg",
        "Enables rapid bedside point-of-care ultrasound imaging in trauma bays, ICU, and emergency triage.",
    ),
    (
        "Nebulizers",
        "Compressor and ultrasonic respiratory nebulizers",
        "/images/equipment/nebulizer.jpg",
        "Converts prescribed liquid respiratory medication into inhalable mist for acute airway care.",
    ),
    (
        "Pulse Oximeters",
        "Handheld and bedside SpO2 oxygen saturation monitors",
        "/images/equipment/pulse-oximeter.jpg",
        "Provides fast, non-invasive measurement of peripheral blood oxygen saturation (SpO2) and pulse rate.",
    ),
)

_CATEGORY_IMAGE_ALIASES: dict[str, str] = {
    "patient monitors": "/images/equipment/cardiac-monitor.jpg",
    "stretchers": "/images/equipment/patient-stretcher.jpg",
}

_CATEGORY_IMAGE_MAP: dict[str, str] = {
    name.lower(): img for name, _d, img, _u in DEFAULT_CATEGORIES
} | _CATEGORY_IMAGE_ALIASES

_CATEGORY_USAGE_MAP: dict[str, str] = {
    name.lower(): usage for name, _d, _img, usage in DEFAULT_CATEGORIES
}
_CATEGORY_USAGE_MAP["patient monitors"] = _CATEGORY_USAGE_MAP["cardiac monitors"]
_CATEGORY_USAGE_MAP["stretchers"] = _CATEGORY_USAGE_MAP["patient stretchers"]


def resolve_default_image_url(category: str | None) -> str | None:
    if not category:
        return None
    key = category.strip().lower()
    if key in _CATEGORY_IMAGE_MAP:
        return _CATEGORY_IMAGE_MAP[key]
    for cat_key, url in _CATEGORY_IMAGE_MAP.items():
        if cat_key in key or key in cat_key:
            return url
    return None


def resolve_default_usage_description(category: str | None) -> str | None:
    if not category:
        return None
    key = category.strip().lower()
    if key in _CATEGORY_USAGE_MAP:
        return _CATEGORY_USAGE_MAP[key]
    for cat_key, desc_text in _CATEGORY_USAGE_MAP.items():
        if cat_key in key or key in cat_key:
            return desc_text
    return None

EQUIPMENT_STATUS_LABELS: dict[EquipmentStatus, str] = {
    EquipmentStatus.AVAILABLE: "Available",
    EquipmentStatus.IN_USE: "In Use",
    EquipmentStatus.RESERVED: "Reserved",
    EquipmentStatus.UNDER_MAINTENANCE: "Under Maintenance",
    EquipmentStatus.PENDING_INSPECTION: "Pending Inspection",
    EquipmentStatus.UNAVAILABLE: "Unavailable",
}

MAINTENANCE_TYPE_LABELS: dict[MaintenanceType, str] = {
    MaintenanceType.PREVENTIVE: "Preventive Maintenance",
    MaintenanceType.FAULT_REPAIR: "Fault Repair",
    MaintenanceType.CALIBRATION: "Calibration",
    MaintenanceType.INSPECTION: "Safety Inspection",
}

MAINTENANCE_STATUS_LABELS: dict[MaintenanceStatus, str] = {
    MaintenanceStatus.SCHEDULED: "Scheduled",
    MaintenanceStatus.IN_PROGRESS: "In Progress",
    MaintenanceStatus.COMPLETED: "Completed",
    MaintenanceStatus.CANCELLED: "Cancelled",
}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _today() -> date:
    return _utcnow().date()


def _log_audit(
    db: Session,
    device: EquipmentDevice,
    *,
    event_type: str,
    details: str,
    actor: User,
    previous_status: str | None = None,
    new_status: str | None = None,
    activity_tone: ActivityTone = ActivityTone.INFO,
) -> None:
    db.add(
        EquipmentAuditHistory(
            device_id=device.id,
            equipment_code=device.equipment_code,
            equipment_name=device.name,
            event_type=event_type,
            previous_status=previous_status,
            new_status=new_status,
            details=details[:500],
            staff_user_id=actor.id,
            staff_name=actor.full_name,
        )
    )
    # Non-PII operational feed entry.
    db.add(
        OperationalActivity(
            category="Equipment",
            summary=f"{device.equipment_code} ({device.category}): {event_type.replace('_', ' ')}."[:300],
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=activity_tone,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )


def ensure_default_categories(db: Session) -> None:
    """Idempotently ensure all 12 standard hospital equipment categories & image URLs exist."""
    existing = {
        cat.name.lower(): cat
        for cat in db.execute(select(EquipmentCategory)).scalars().all()
    }
    changed = False
    for name, desc_text, img_url, usage_desc in DEFAULT_CATEGORIES:
        current = existing.get(name.lower())
        if current is None:
            db.add(
                EquipmentCategory(
                    name=name,
                    description=desc_text,
                    image_url=img_url,
                    usage_description=usage_desc,
                    is_default=True,
                )
            )
            changed = True
        else:
            if not current.image_url:
                current.image_url = img_url
                changed = True
            if not current.usage_description:
                current.usage_description = usage_desc
                changed = True
    if changed:
        try:
            db.commit()
        except IntegrityError:
            db.rollback()


def list_categories(db: Session) -> list[EquipmentCategoryResponse]:
    ensure_default_categories(db)
    categories = db.execute(
        select(EquipmentCategory).order_by(EquipmentCategory.name)
    ).scalars().all()
    counts = dict(
        db.execute(
            select(EquipmentDevice.category, func.count(EquipmentDevice.id))
            .group_by(EquipmentDevice.category)
        ).all()
    )
    return [
        EquipmentCategoryResponse(
            id=cat.id,
            name=cat.name,
            description=cat.description,
            image_url=cat.image_url or resolve_default_image_url(cat.name),
            usage_description=cat.usage_description or resolve_default_usage_description(cat.name),
            is_default=cat.is_default,
            device_count=int(counts.get(cat.name, 0)),
        )
        for cat in categories
    ]


def create_category(
    db: Session, payload: EquipmentCategoryCreateRequest, actor: User
) -> EquipmentCategoryResponse:
    existing = db.execute(
        select(EquipmentCategory).where(
            func.lower(EquipmentCategory.name) == payload.name.lower()
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Category '{payload.name}' already exists.",
        )
    cat = EquipmentCategory(
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
        image_url=(
            payload.image_url.strip()
            if payload.image_url and payload.image_url.strip()
            else resolve_default_image_url(payload.name)
        ),
        usage_description=(
            payload.usage_description.strip()
            if payload.usage_description and payload.usage_description.strip()
            else resolve_default_usage_description(payload.name)
        ),
        is_default=False,
    )
    db.add(cat)
    db.add(
        OperationalActivity(
            category="Equipment",
            summary=f"Added equipment category '{cat.name}'.",
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.INFO,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(cat)
    return EquipmentCategoryResponse(
        id=cat.id,
        name=cat.name,
        description=cat.description,
        image_url=cat.image_url,
        usage_description=cat.usage_description,
        is_default=cat.is_default,
        device_count=0,
    )


def _active_assignments_by_device(
    db: Session, device_ids: list[uuid.UUID]
) -> dict[uuid.UUID, EquipmentAssignment]:
    if not device_ids:
        return {}
    rows = db.execute(
        select(EquipmentAssignment).where(
            EquipmentAssignment.device_id.in_(device_ids),
            EquipmentAssignment.status == EquipmentAssignmentStatus.ACTIVE,
        )
    ).scalars().all()
    return {row.device_id: row for row in rows}


def _category_quantities(
    db: Session,
) -> dict[str, tuple[int, int, int, int]]:
    """Return {category_lower: (total, available, in_use, maintenance)} from PostgreSQL."""
    counts: dict[str, list[int]] = {}
    rows = db.execute(
        select(EquipmentDevice.category, EquipmentDevice.status)
    ).all()
    for cat_name, dev_status in rows:
        key = cat_name.strip().lower()
        bucket = counts.setdefault(key, [0, 0, 0, 0])
        bucket[0] += 1
        if dev_status == EquipmentStatus.AVAILABLE:
            bucket[1] += 1
        elif dev_status in (EquipmentStatus.IN_USE, EquipmentStatus.RESERVED):
            bucket[2] += 1
        elif dev_status == EquipmentStatus.UNDER_MAINTENANCE:
            bucket[3] += 1
    return {k: (v[0], v[1], v[2], v[3]) for k, v in counts.items()}


def _to_device_response(
    device: EquipmentDevice,
    active_assignment: EquipmentAssignment | None = None,
    qty_tuple: tuple[int, int, int, int] | None = None,
) -> EquipmentDeviceResponse:
    today = _today()
    overdue = (
        device.maintenance_due_date is not None
        and device.maintenance_due_date < today
        and device.status != EquipmentStatus.UNDER_MAINTENANCE
    )
    if device.status == EquipmentStatus.UNDER_MAINTENANCE:
        maint_label = "Under Maintenance"
    elif overdue:
        maint_label = "Maintenance Overdue"
    elif device.status == EquipmentStatus.PENDING_INSPECTION:
        maint_label = "Pending Inspection"
    else:
        maint_label = "Up to Date"

    total_q, avail_q, use_q, maint_q = qty_tuple if qty_tuple is not None else (
        1,
        1 if device.status == EquipmentStatus.AVAILABLE else 0,
        1 if device.status in (EquipmentStatus.IN_USE, EquipmentStatus.RESERVED) else 0,
        1 if device.status == EquipmentStatus.UNDER_MAINTENANCE else 0,
    )

    summary = None
    if active_assignment is not None:
        summary = ActiveAssignmentSummary(
            id=active_assignment.id,
            target_type=active_assignment.target_type,
            patient_id=active_assignment.patient_id,
            patient_code=active_assignment.patient_code,
            patient_name=active_assignment.patient_name,
            encounter_id=active_assignment.encounter_id,
            target_department=active_assignment.target_department,
            target_location=active_assignment.target_location,
            assigned_by_name=active_assignment.assigned_by_name,
            assigned_at=active_assignment.assigned_at,
            expected_return_at=active_assignment.expected_return_at,
            notes=active_assignment.notes,
        )
    return EquipmentDeviceResponse(
        id=device.id,
        equipment_code=device.equipment_code,
        name=device.name,
        category=device.category,
        equipment_type=device.equipment_type,
        manufacturer=device.manufacturer,
        model_number=device.model_number,
        serial_number=device.serial_number,
        department=device.department,
        location=device.location,
        purchase_date=device.purchase_date,
        warranty_expiry_date=device.warranty_expiry_date,
        last_maintenance_date=device.last_maintenance_date,
        maintenance_due_date=device.maintenance_due_date,
        maintenance_overdue=overdue,
        maintenance_status_label=maint_label,
        image_url=device.image_url or resolve_default_image_url(device.category),
        usage_description=device.usage_description or resolve_default_usage_description(device.category),
        total_quantity=total_q,
        available_quantity=avail_q,
        in_use_quantity=use_q,
        maintenance_quantity=maint_q,
        status=device.status,
        status_label=EQUIPMENT_STATUS_LABELS.get(device.status, device.status.value),
        active_assignment=summary,
        is_synthetic=device.is_synthetic_seed,
        created_at=device.created_at,
        updated_at=device.updated_at,
    )


def _to_assignment_response(
    row: EquipmentAssignment,
    device: EquipmentDevice | None,
) -> EquipmentAssignmentResponse:
    return EquipmentAssignmentResponse(
        id=row.id,
        device_id=row.device_id,
        equipment_code=device.equipment_code if device else "Unknown",
        equipment_name=device.name if device else "Unknown",
        category=device.category if device else "Unknown",
        target_type=row.target_type,
        patient_id=row.patient_id,
        patient_code=row.patient_code,
        patient_name=row.patient_name,
        encounter_id=row.encounter_id,
        target_department=row.target_department,
        target_location=row.target_location,
        assigned_by_name=row.assigned_by_name,
        assigned_at=row.assigned_at,
        expected_return_at=row.expected_return_at,
        notes=row.notes,
        status=row.status,
        returned_at=row.returned_at,
        returned_by_name=row.returned_by_name,
        return_notes=row.return_notes,
        inspected_at=row.inspected_at,
        inspected_by_name=row.inspected_by_name,
        cleaning_confirmed=row.cleaning_confirmed,
        safety_check_confirmed=row.safety_check_confirmed,
    )


def _to_maintenance_response(
    row: EquipmentMaintenanceRecord,
    device: EquipmentDevice | None,
) -> MaintenanceRecordResponse:
    return MaintenanceRecordResponse(
        id=row.id,
        device_id=row.device_id,
        equipment_code=device.equipment_code if device else "Unknown",
        equipment_name=device.name if device else "Unknown",
        department=device.department if device else "Unknown",
        maintenance_type=row.maintenance_type,
        maintenance_type_label=MAINTENANCE_TYPE_LABELS.get(
            row.maintenance_type, row.maintenance_type.value
        ),
        description=row.description,
        technician_name=row.technician_name,
        scheduled_date=row.scheduled_date,
        started_at=row.started_at,
        completed_at=row.completed_at,
        status=row.status,
        status_label=MAINTENANCE_STATUS_LABELS.get(row.status, row.status.value),
        resolution_notes=row.resolution_notes,
        reported_by_name=row.reported_by_name,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _to_consumable_response(item: ConsumableStockItem) -> ConsumableStockResponse:
    today = _today()
    expiring_soon = (
        item.expiry_date is not None
        and item.expiry_date <= today + timedelta(days=30)
    )
    return ConsumableStockResponse(
        id=item.id,
        item_code=item.item_code,
        name=item.name,
        category=item.category,
        unit=item.unit,
        available_quantity=item.available_quantity,
        minimum_stock_level=item.minimum_stock_level,
        department=item.department,
        expiry_date=item.expiry_date,
        supplier_name=item.supplier_name,
        supplier_contact=item.supplier_contact,
        low_stock=item.available_quantity < item.minimum_stock_level,
        expiring_soon=expiring_soon,
        updated_at=item.updated_at,
    )


def _resolve_department(db: Session, department_name: str) -> Department | None:
    return db.execute(
        select(Department).where(
            or_(
                func.lower(Department.name) == department_name.strip().lower(),
                func.lower(Department.code) == department_name.strip().lower(),
            )
        )
    ).scalar_one_or_none()


def _resolve_category(db: Session, category_name: str) -> EquipmentCategory | None:
    return db.execute(
        select(EquipmentCategory).where(
            func.lower(EquipmentCategory.name) == category_name.strip().lower()
        )
    ).scalar_one_or_none()


def get_equipment_summary(db: Session) -> EquipmentSummaryResponse:
    devices = db.execute(select(EquipmentDevice)).scalars().all()
    today = _today()
    consumables = db.execute(select(ConsumableStockItem)).scalars().all()

    overdue_count = sum(
        1
        for d in devices
        if d.maintenance_due_date is not None
        and d.maintenance_due_date < today
        and d.status != EquipmentStatus.UNDER_MAINTENANCE
    )
    low_stock_count = sum(
        1 for c in consumables if c.available_quantity < c.minimum_stock_level
    )
    expiring_count = sum(
        1
        for c in consumables
        if c.expiry_date is not None and c.expiry_date <= today + timedelta(days=30)
    )
    return EquipmentSummaryResponse(
        total_equipment=len(devices),
        available_equipment=sum(1 for d in devices if d.status == EquipmentStatus.AVAILABLE),
        in_use_equipment=sum(1 for d in devices if d.status == EquipmentStatus.IN_USE),
        reserved_equipment=sum(1 for d in devices if d.status == EquipmentStatus.RESERVED),
        under_maintenance_equipment=sum(
            1 for d in devices if d.status == EquipmentStatus.UNDER_MAINTENANCE
        ),
        pending_inspection_equipment=sum(
            1 for d in devices if d.status == EquipmentStatus.PENDING_INSPECTION
        ),
        unavailable_equipment=sum(
            1 for d in devices if d.status == EquipmentStatus.UNAVAILABLE
        ),
        overdue_maintenance_count=overdue_count,
        low_stock_alert_count=low_stock_count,
        expiring_consumable_count=expiring_count,
    )


def list_devices(
    db: Session,
    *,
    query: str | None = None,
    department: str | None = None,
    category: str | None = None,
    device_status: EquipmentStatus | None = None,
) -> list[EquipmentDeviceResponse]:
    stmt = select(EquipmentDevice)
    if department and department.strip():
        stmt = stmt.where(
            func.lower(EquipmentDevice.department) == department.strip().lower()
        )
    if category and category.strip():
        stmt = stmt.where(
            func.lower(EquipmentDevice.category) == category.strip().lower()
        )
    if device_status is not None:
        stmt = stmt.where(EquipmentDevice.status == device_status)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                EquipmentDevice.equipment_code.ilike(pattern),
                EquipmentDevice.name.ilike(pattern),
                EquipmentDevice.category.ilike(pattern),
                EquipmentDevice.equipment_type.ilike(pattern),
                EquipmentDevice.department.ilike(pattern),
                EquipmentDevice.location.ilike(pattern),
                EquipmentDevice.serial_number.ilike(pattern),
            )
        )
    rows = db.execute(stmt.order_by(EquipmentDevice.equipment_code)).scalars().all()
    active_map = _active_assignments_by_device(db, [r.id for r in rows])
    qty_map = _category_quantities(db)
    return [
        _to_device_response(
            r,
            active_map.get(r.id),
            qty_map.get(r.category.strip().lower()),
        )
        for r in rows
    ]


def create_device(
    db: Session, payload: EquipmentDeviceCreateRequest, actor: User
) -> EquipmentDeviceResponse:
    ensure_default_categories(db)
    code_upper = payload.equipment_code.upper()
    existing = db.execute(
        select(EquipmentDevice).where(
            func.lower(EquipmentDevice.equipment_code) == code_upper.lower()
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Equipment ID '{code_upper}' already exists.",
        )

    dept = _resolve_department(db, payload.department)
    cat = _resolve_category(db, payload.category)

    device = EquipmentDevice(
        equipment_code=code_upper,
        name=payload.name,
        category_id=cat.id if cat else None,
        category=cat.name if cat else payload.category,
        equipment_type=payload.equipment_type,
        manufacturer=payload.manufacturer,
        model_number=payload.model_number,
        serial_number=payload.serial_number,
        department=dept.name if dept else payload.department,
        department_id=dept.id if dept else None,
        location=payload.location,
        purchase_date=payload.purchase_date,
        warranty_expiry_date=payload.warranty_expiry_date,
        last_maintenance_date=payload.last_maintenance_date,
        maintenance_due_date=payload.maintenance_due_date,
        image_url=payload.image_url or (cat.image_url if cat else None) or resolve_default_image_url(payload.category),
        usage_description=(
            payload.usage_description
            or (cat.usage_description if cat else None)
            or resolve_default_usage_description(payload.category)
        ),
        status=payload.status,
        is_synthetic_seed=False,
    )
    try:
        db.add(device)
        db.flush()
        _log_audit(
            db,
            device,
            event_type="registered",
            details=(
                f"Registered {device.name} ({device.category}) in "
                f"{device.department} — {device.location}."
            ),
            actor=actor,
            previous_status=None,
            new_status=device.status.value,
            activity_tone=ActivityTone.SUCCESS,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Duplicate equipment ID or serial number.",
        ) from exc
    db.refresh(device)
    qty_map = _category_quantities(db)
    return _to_device_response(
        device,
        None,
        qty_map.get(device.category.strip().lower()),
    )


def update_device(
    db: Session,
    device_id: uuid.UUID,
    payload: EquipmentDeviceUpdateRequest,
    actor: User,
) -> EquipmentDeviceResponse:
    device = db.execute(
        select(EquipmentDevice)
        .where(EquipmentDevice.id == device_id)
        .with_for_update()
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    prev_status = device.status
    data = payload.model_dump(exclude_unset=True)

    # Guard against bypassing inspection or active assignment via direct status edit.
    if "status" in data and data["status"] is not None:
        new_status: EquipmentStatus = data["status"]
        if prev_status == EquipmentStatus.IN_USE and new_status == EquipmentStatus.AVAILABLE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Use Return Equipment and Safety Inspection before marking In Use equipment Available.",
            )
        if prev_status == EquipmentStatus.PENDING_INSPECTION and new_status == EquipmentStatus.AVAILABLE:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Complete cleaning and safety inspection clearance before marking equipment Available.",
            )
        device.status = new_status

    for field in (
        "name",
        "equipment_type",
        "manufacturer",
        "model_number",
        "serial_number",
        "location",
        "purchase_date",
        "warranty_expiry_date",
        "last_maintenance_date",
        "maintenance_due_date",
        "image_url",
        "usage_description",
    ):
        if field in data:
            val = data[field]
            if isinstance(val, str):
                val = val.strip() or None
            setattr(device, field, val)

    if "department" in data and data["department"]:
        dept = _resolve_department(db, data["department"])
        device.department = dept.name if dept else data["department"].strip()
        device.department_id = dept.id if dept else None

    if "category" in data and data["category"]:
        cat = _resolve_category(db, data["category"])
        device.category = cat.name if cat else data["category"].strip()
        device.category_id = cat.id if cat else None

    event_type = "status_changed" if device.status != prev_status else "updated"
    try:
        _log_audit(
            db,
            device,
            event_type=event_type,
            details=(
                f"Status updated from {EQUIPMENT_STATUS_LABELS[prev_status]} to "
                f"{EQUIPMENT_STATUS_LABELS[device.status]}."
                if event_type == "status_changed"
                else f"Updated equipment details for {device.equipment_code}."
            ),
            actor=actor,
            previous_status=prev_status.value,
            new_status=device.status.value,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Serial number already belongs to another device.",
        ) from exc

    db.refresh(device)
    active_map = _active_assignments_by_device(db, [device.id])
    qty_map = _category_quantities(db)
    return _to_device_response(
        device,
        active_map.get(device.id),
        qty_map.get(device.category.strip().lower()),
    )


def get_device_detail(db: Session, device_id: uuid.UUID) -> EquipmentDetailResponse:
    device = db.execute(
        select(EquipmentDevice).where(EquipmentDevice.id == device_id)
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    assignments = db.execute(
        select(EquipmentAssignment)
        .where(EquipmentAssignment.device_id == device_id)
        .order_by(desc(EquipmentAssignment.assigned_at))
    ).scalars().all()
    active = next(
        (a for a in assignments if a.status == EquipmentAssignmentStatus.ACTIVE),
        None,
    )
    maint = db.execute(
        select(EquipmentMaintenanceRecord)
        .where(EquipmentMaintenanceRecord.device_id == device_id)
        .order_by(desc(EquipmentMaintenanceRecord.created_at))
    ).scalars().all()
    history = db.execute(
        select(EquipmentAuditHistory)
        .where(EquipmentAuditHistory.device_id == device_id)
        .order_by(desc(EquipmentAuditHistory.created_at))
    ).scalars().all()

    qty_map = _category_quantities(db)
    return EquipmentDetailResponse(
        device=_to_device_response(
            device, active, qty_map.get(device.category.strip().lower())
        ),
        assignments=[_to_assignment_response(a, device) for a in assignments],
        maintenance_records=[_to_maintenance_response(m, device) for m in maint],
        history=[
            EquipmentAuditHistoryResponse(
                id=h.id,
                device_id=h.device_id,
                equipment_code=h.equipment_code,
                equipment_name=h.equipment_name,
                event_type=h.event_type,
                previous_status=h.previous_status,
                new_status=h.new_status,
                details=h.details,
                staff_name=h.staff_name,
                created_at=h.created_at,
            )
            for h in history
        ],
    )


def assign_device(
    db: Session,
    device_id: uuid.UUID,
    payload: EquipmentAssignRequest,
    actor: User,
) -> EquipmentAssignmentResponse:
    """Transaction-safe equipment assignment preventing duplicate concurrent allocations."""
    device = db.execute(
        select(EquipmentDevice)
        .where(EquipmentDevice.id == device_id)
        .with_for_update()
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    if device.status not in (EquipmentStatus.AVAILABLE, EquipmentStatus.RESERVED):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot assign {device.equipment_code}: current status is "
                f"'{EQUIPMENT_STATUS_LABELS[device.status]}'."
            ),
        )

    existing_active = db.execute(
        select(EquipmentAssignment).where(
            EquipmentAssignment.device_id == device.id,
            EquipmentAssignment.status == EquipmentAssignmentStatus.ACTIVE,
        )
    ).scalar_one_or_none()
    if existing_active is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This device already has an active assignment.",
        )

    patient_code = None
    patient_name = None
    patient_uuid = payload.patient_id
    encounter_uuid = payload.encounter_id
    target_dept = payload.target_department.strip() if payload.target_department else None
    target_loc = payload.target_location.strip() if payload.target_location else None

    if payload.target_type == EquipmentAssignmentTarget.PATIENT:
        patient: Patient | None = None
        if encounter_uuid is not None:
            enc = db.execute(
                select(Encounter).where(Encounter.id == encounter_uuid)
            ).scalar_one_or_none()
            if enc is None:
                raise HTTPException(status_code=404, detail="Encounter not found.")
            patient_uuid = enc.patient_id
            target_dept = target_dept or enc.department
        if patient_uuid is None:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Select a registered patient for patient assignment.",
            )
        patient = db.execute(
            select(Patient).where(Patient.id == patient_uuid)
        ).scalar_one_or_none()
        if patient is None:
            raise HTTPException(status_code=404, detail="Patient not found.")
        patient_code = patient.patient_code
        patient_name = patient.full_name
        target_label = f"patient {patient_code}"
    elif payload.target_type == EquipmentAssignmentTarget.DEPARTMENT:
        if not target_dept:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specify a destination department.",
            )
        target_label = f"department {target_dept}"
    else:
        if not target_loc:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Specify a destination hospital location.",
            )
        target_label = f"location {target_loc}"

    prev_status = device.status
    device.status = EquipmentStatus.IN_USE
    if target_dept:
        dept = _resolve_department(db, target_dept)
        device.department = dept.name if dept else target_dept
        device.department_id = dept.id if dept else device.department_id
    if target_loc:
        device.location = target_loc

    assignment = EquipmentAssignment(
        device_id=device.id,
        target_type=payload.target_type,
        patient_id=patient_uuid,
        encounter_id=encounter_uuid,
        patient_code=patient_code,
        patient_name=patient_name,
        target_department=target_dept,
        target_location=target_loc,
        assigned_by_user_id=actor.id,
        assigned_by_name=actor.full_name,
        assigned_at=_utcnow(),
        expected_return_at=payload.expected_return_at,
        notes=payload.notes.strip() if payload.notes else None,
        status=EquipmentAssignmentStatus.ACTIVE,
    )
    db.add(assignment)
    _log_audit(
        db,
        device,
        event_type="assigned",
        details=f"Assigned {device.equipment_code} to {target_label}.",
        actor=actor,
        previous_status=prev_status.value,
        new_status=EquipmentStatus.IN_USE.value,
        activity_tone=ActivityTone.INFO,
    )
    db.commit()
    db.refresh(assignment)
    return _to_assignment_response(assignment, device)


def return_device(
    db: Session,
    device_id: uuid.UUID,
    payload: EquipmentReturnRequest,
    actor: User,
) -> EquipmentDeviceResponse:
    """Return an assigned device into PENDING_INSPECTION state."""
    device = db.execute(
        select(EquipmentDevice)
        .where(EquipmentDevice.id == device_id)
        .with_for_update()
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    active = db.execute(
        select(EquipmentAssignment).where(
            EquipmentAssignment.device_id == device.id,
            EquipmentAssignment.status == EquipmentAssignmentStatus.ACTIVE,
        )
    ).scalar_one_or_none()
    if active is None and device.status != EquipmentStatus.IN_USE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Equipment is not currently assigned or in use.",
        )

    now = _utcnow()
    prev_status = device.status
    if active is not None:
        active.status = EquipmentAssignmentStatus.RETURNED
        active.returned_at = now
        active.returned_by_user_id = actor.id
        active.returned_by_name = actor.full_name
        active.return_notes = (
            payload.return_notes.strip() if payload.return_notes else None
        )

    device.status = EquipmentStatus.PENDING_INSPECTION
    _log_audit(
        db,
        device,
        event_type="returned",
        details=(
            f"Returned {device.equipment_code}. Pending cleaning and safety inspection "
            "before returning to Available status."
        ),
        actor=actor,
        previous_status=prev_status.value,
        new_status=EquipmentStatus.PENDING_INSPECTION.value,
        activity_tone=ActivityTone.WARNING,
    )
    db.commit()
    db.refresh(device)
    return _to_device_response(device)


def clear_inspection(
    db: Session,
    device_id: uuid.UUID,
    payload: EquipmentInspectionRequest,
    actor: User,
) -> EquipmentDeviceResponse:
    """Clear a returned device for reuse only after cleaning and safety checks."""
    if not (payload.cleaning_confirmed and payload.safety_check_confirmed):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Both cleaning and safety inspection must be confirmed before clearing equipment.",
        )

    device = db.execute(
        select(EquipmentDevice)
        .where(EquipmentDevice.id == device_id)
        .with_for_update()
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    if device.status != EquipmentStatus.PENDING_INSPECTION:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only devices in Pending Inspection status can be cleared via inspection.",
        )

    latest_returned = db.execute(
        select(EquipmentAssignment)
        .where(
            EquipmentAssignment.device_id == device.id,
            EquipmentAssignment.status == EquipmentAssignmentStatus.RETURNED,
        )
        .order_by(desc(EquipmentAssignment.returned_at))
        .limit(1)
    ).scalar_one_or_none()

    now = _utcnow()
    if latest_returned is not None:
        latest_returned.inspected_at = now
        latest_returned.inspected_by_user_id = actor.id
        latest_returned.inspected_by_name = actor.full_name
        latest_returned.cleaning_confirmed = True
        latest_returned.safety_check_confirmed = True

    device.status = EquipmentStatus.AVAILABLE
    notes_suffix = f" Notes: {payload.notes.strip()}" if payload.notes else ""
    _log_audit(
        db,
        device,
        event_type="inspected",
        details=f"Cleaning and safety inspection cleared for {device.equipment_code}.{notes_suffix}",
        actor=actor,
        previous_status=EquipmentStatus.PENDING_INSPECTION.value,
        new_status=EquipmentStatus.AVAILABLE.value,
        activity_tone=ActivityTone.SUCCESS,
    )
    db.commit()
    db.refresh(device)
    return _to_device_response(device)


def list_assignments(
    db: Session,
    *,
    active_only: bool = False,
) -> list[EquipmentAssignmentResponse]:
    stmt = select(EquipmentAssignment).order_by(desc(EquipmentAssignment.assigned_at))
    if active_only:
        stmt = stmt.where(EquipmentAssignment.status == EquipmentAssignmentStatus.ACTIVE)
    rows = db.execute(stmt.limit(150)).scalars().all()
    device_ids = list({r.device_id for r in rows})
    devices = (
        {
            d.id: d
            for d in db.execute(
                select(EquipmentDevice).where(EquipmentDevice.id.in_(device_ids))
            ).scalars().all()
        }
        if device_ids
        else {}
    )
    return [_to_assignment_response(r, devices.get(r.device_id)) for r in rows]


def list_maintenance_records(db: Session) -> list[MaintenanceRecordResponse]:
    rows = db.execute(
        select(EquipmentMaintenanceRecord)
        .order_by(desc(EquipmentMaintenanceRecord.created_at))
        .limit(150)
    ).scalars().all()
    device_ids = list({r.device_id for r in rows})
    devices = (
        {
            d.id: d
            for d in db.execute(
                select(EquipmentDevice).where(EquipmentDevice.id.in_(device_ids))
            ).scalars().all()
        }
        if device_ids
        else {}
    )
    return [_to_maintenance_response(r, devices.get(r.device_id)) for r in rows]


def create_maintenance_record(
    db: Session,
    payload: MaintenanceCreateRequest,
    actor: User,
) -> MaintenanceRecordResponse:
    device = db.execute(
        select(EquipmentDevice)
        .where(EquipmentDevice.id == payload.device_id)
        .with_for_update()
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    if device.status == EquipmentStatus.IN_USE and payload.mark_under_maintenance:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Return the equipment from active assignment before putting it Under Maintenance.",
        )

    prev_status = device.status
    initial_status = (
        MaintenanceStatus.IN_PROGRESS
        if payload.mark_under_maintenance
        else MaintenanceStatus.SCHEDULED
    )
    record = EquipmentMaintenanceRecord(
        device_id=device.id,
        maintenance_type=payload.maintenance_type,
        description=payload.description.strip(),
        technician_name=payload.technician_name.strip(),
        scheduled_date=payload.scheduled_date,
        started_at=_utcnow() if initial_status == MaintenanceStatus.IN_PROGRESS else None,
        status=initial_status,
        reported_by_user_id=actor.id,
        reported_by_name=actor.full_name,
    )
    db.add(record)

    if payload.mark_under_maintenance:
        device.status = EquipmentStatus.UNDER_MAINTENANCE
    elif payload.scheduled_date:
        device.maintenance_due_date = payload.scheduled_date

    event_type = (
        "fault_reported"
        if payload.maintenance_type == MaintenanceType.FAULT_REPAIR
        else "maintenance_scheduled"
    )
    _log_audit(
        db,
        device,
        event_type=event_type,
        details=(
            f"{MAINTENANCE_TYPE_LABELS[payload.maintenance_type]} assigned to "
            f"{record.technician_name}: {record.description}"
        ),
        actor=actor,
        previous_status=prev_status.value,
        new_status=device.status.value,
        activity_tone=ActivityTone.WARNING,
    )
    db.commit()
    db.refresh(record)
    return _to_maintenance_response(record, device)


def update_maintenance_record(
    db: Session,
    record_id: uuid.UUID,
    payload: MaintenanceUpdateRequest,
    actor: User,
) -> MaintenanceRecordResponse:
    record = db.execute(
        select(EquipmentMaintenanceRecord).where(
            EquipmentMaintenanceRecord.id == record_id
        )
    ).scalar_one_or_none()
    if record is None:
        raise HTTPException(status_code=404, detail="Maintenance record not found.")

    device = db.execute(
        select(EquipmentDevice)
        .where(EquipmentDevice.id == record.device_id)
        .with_for_update()
    ).scalar_one_or_none()
    if device is None:
        raise HTTPException(status_code=404, detail="Equipment not found.")

    prev_device_status = device.status
    now = _utcnow()
    record.status = payload.status
    if payload.technician_name:
        record.technician_name = payload.technician_name.strip()
    if payload.resolution_notes is not None:
        record.resolution_notes = payload.resolution_notes.strip() or None

    if payload.status == MaintenanceStatus.IN_PROGRESS:
        record.started_at = record.started_at or now
        if device.status != EquipmentStatus.IN_USE:
            device.status = EquipmentStatus.UNDER_MAINTENANCE
    elif payload.status == MaintenanceStatus.COMPLETED:
        record.completed_at = now
        device.last_maintenance_date = _today()
        if payload.next_maintenance_due_date:
            device.maintenance_due_date = payload.next_maintenance_due_date
        if payload.restore_available and device.status == EquipmentStatus.UNDER_MAINTENANCE:
            device.status = EquipmentStatus.AVAILABLE
        elif device.status == EquipmentStatus.UNDER_MAINTENANCE:
            device.status = EquipmentStatus.PENDING_INSPECTION
    elif payload.status == MaintenanceStatus.CANCELLED:
        if device.status == EquipmentStatus.UNDER_MAINTENANCE:
            device.status = EquipmentStatus.PENDING_INSPECTION

    _log_audit(
        db,
        device,
        event_type=(
            "maintenance_completed"
            if payload.status == MaintenanceStatus.COMPLETED
            else "status_changed"
        ),
        details=(
            f"Maintenance status updated to {MAINTENANCE_STATUS_LABELS[payload.status]}"
            f"{f' — {record.resolution_notes}' if record.resolution_notes else ''}."
        ),
        actor=actor,
        previous_status=prev_device_status.value,
        new_status=device.status.value,
        activity_tone=(
            ActivityTone.SUCCESS
            if payload.status == MaintenanceStatus.COMPLETED
            else ActivityTone.INFO
        ),
    )
    db.commit()
    db.refresh(record)
    return _to_maintenance_response(record, device)


def list_consumables(db: Session) -> list[ConsumableStockResponse]:
    rows = db.execute(
        select(ConsumableStockItem).order_by(ConsumableStockItem.name)
    ).scalars().all()
    return [_to_consumable_response(r) for r in rows]


def create_consumable(
    db: Session, payload: ConsumableCreateRequest, actor: User
) -> ConsumableStockResponse:
    code_upper = payload.item_code.strip().upper()
    existing = db.execute(
        select(ConsumableStockItem).where(
            func.lower(ConsumableStockItem.item_code) == code_upper.lower()
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Consumable item code '{code_upper}' already exists.",
        )
    item = ConsumableStockItem(
        item_code=code_upper,
        name=payload.name.strip(),
        category=payload.category.strip(),
        unit=payload.unit.strip(),
        available_quantity=payload.available_quantity,
        minimum_stock_level=payload.minimum_stock_level,
        department=payload.department.strip(),
        expiry_date=payload.expiry_date,
        supplier_name=payload.supplier_name.strip() if payload.supplier_name else None,
        supplier_contact=payload.supplier_contact.strip() if payload.supplier_contact else None,
        is_synthetic_seed=False,
    )
    db.add(item)
    db.add(
        OperationalActivity(
            category="Supplies",
            summary=f"Registered consumable stock {item.item_code} ({item.available_quantity} {item.unit}).",
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.INFO,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(item)
    return _to_consumable_response(item)


def update_consumable(
    db: Session,
    item_id: uuid.UUID,
    payload: ConsumableUpdateRequest,
    actor: User,
) -> ConsumableStockResponse:
    item = db.execute(
        select(ConsumableStockItem).where(ConsumableStockItem.id == item_id)
    ).scalar_one_or_none()
    if item is None:
        raise HTTPException(status_code=404, detail="Consumable item not found.")

    data = payload.model_dump(exclude_unset=True)
    for field, val in data.items():
        if isinstance(val, str):
            val = val.strip() or None
        setattr(item, field, val)

    tone = (
        ActivityTone.WARNING
        if item.available_quantity < item.minimum_stock_level
        else ActivityTone.INFO
    )
    db.add(
        OperationalActivity(
            category="Supplies",
            summary=f"Updated stock {item.item_code}: {item.available_quantity}/{item.minimum_stock_level} {item.unit}.",
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=tone,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(item)
    return _to_consumable_response(item)


def list_equipment_alerts(db: Session) -> list[EquipmentAlertItem]:
    alerts: list[EquipmentAlertItem] = []
    today = _today()

    devices = db.execute(select(EquipmentDevice)).scalars().all()
    for d in devices:
        if (
            d.maintenance_due_date is not None
            and d.maintenance_due_date < today
            and d.status != EquipmentStatus.UNDER_MAINTENANCE
        ):
            alerts.append(
                EquipmentAlertItem(
                    id=f"maint-{d.id}",
                    alert_type="overdue_maintenance",
                    severity="critical",
                    title="Overdue Preventive Maintenance",
                    message=(
                        f"{d.name} ({d.equipment_code}) maintenance was due on "
                        f"{d.maintenance_due_date.isoformat()}."
                    ),
                    department=d.department,
                    reference_code=d.equipment_code,
                    due_date=d.maintenance_due_date,
                )
            )
        if d.status == EquipmentStatus.PENDING_INSPECTION:
            alerts.append(
                EquipmentAlertItem(
                    id=f"insp-{d.id}",
                    alert_type="pending_inspection",
                    severity="warning",
                    title="Awaiting Cleaning & Safety Inspection",
                    message=(
                        f"{d.name} ({d.equipment_code}) was returned and requires "
                        "inspection clearance before reuse."
                    ),
                    department=d.department,
                    reference_code=d.equipment_code,
                )
            )

    consumables = db.execute(select(ConsumableStockItem)).scalars().all()
    soon_cutoff = today + timedelta(days=30)
    for c in consumables:
        if c.available_quantity < c.minimum_stock_level:
            alerts.append(
                EquipmentAlertItem(
                    id=f"stock-{c.id}",
                    alert_type="low_stock",
                    severity="critical" if c.available_quantity == 0 else "warning",
                    title="Low Consumable Stock Alert",
                    message=(
                        f"{c.name}: {c.available_quantity} {c.unit} remaining "
                        f"(minimum {c.minimum_stock_level} {c.unit})."
                    ),
                    department=c.department,
                    reference_code=c.item_code,
                )
            )
        if c.expiry_date is not None and c.expiry_date <= soon_cutoff:
            alerts.append(
                EquipmentAlertItem(
                    id=f"exp-{c.id}",
                    alert_type="expiring_soon",
                    severity="critical" if c.expiry_date < today else "warning",
                    title="Consumable Expiry Warning",
                    message=(
                        f"{c.name} ({c.item_code}) expires on "
                        f"{c.expiry_date.isoformat()}."
                    ),
                    department=c.department,
                    reference_code=c.item_code,
                    due_date=c.expiry_date,
                )
            )
    return alerts


def list_audit_history(
    db: Session,
    *,
    query: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    limit: int = 120,
) -> list[EquipmentAuditHistoryResponse]:
    stmt = select(EquipmentAuditHistory)
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                EquipmentAuditHistory.equipment_code.ilike(pattern),
                EquipmentAuditHistory.equipment_name.ilike(pattern),
                EquipmentAuditHistory.event_type.ilike(pattern),
                EquipmentAuditHistory.details.ilike(pattern),
                EquipmentAuditHistory.staff_name.ilike(pattern),
            )
        )
    if date_from is not None:
        start_dt = datetime.combine(date_from, datetime.min.time(), tzinfo=timezone.utc)
        stmt = stmt.where(EquipmentAuditHistory.created_at >= start_dt)
    if date_to is not None:
        end_dt = datetime.combine(date_to, datetime.max.time(), tzinfo=timezone.utc)
        stmt = stmt.where(EquipmentAuditHistory.created_at <= end_dt)

    rows = db.execute(
        stmt.order_by(desc(EquipmentAuditHistory.created_at)).limit(limit)
    ).scalars().all()
    return [
        EquipmentAuditHistoryResponse(
            id=r.id,
            device_id=r.device_id,
            equipment_code=r.equipment_code,
            equipment_name=r.equipment_name,
            event_type=r.event_type,
            previous_status=r.previous_status,
            new_status=r.new_status,
            details=r.details,
            staff_name=r.staff_name,
            created_at=r.created_at,
        )
        for r in rows
    ]


def seed_sample_equipment_if_empty(db: Session, actor: User) -> dict[str, int]:
    """Optional idempotent sample equipment & consumable initialization for dev DBs."""
    ensure_default_categories(db)
    existing_count = db.execute(
        select(func.count(EquipmentDevice.id))
    ).scalar_one()
    if int(existing_count) > 0:
        return {"devices_created": 0, "consumables_created": 0}

    cat_map = {
        c.name: c.id
        for c in db.execute(select(EquipmentCategory)).scalars().all()
    }
    today = _today()
    due_future = today + timedelta(days=90)
    due_overdue = today - timedelta(days=10)

    specs: list[tuple[str, str, str, str, int, str, str]] = [
        ("VENT", "Mechanical Ventilator", "Ventilators", "ICU Ventilator", 5, "Intensive Care (ICU)", "ICU Equipment Bay"),
        ("MON", "Multi-Parameter Cardiac Monitor", "Cardiac Monitors", "Vital Signs Monitor", 10, "Emergency Dept (ED)", "ED Bay Area"),
        ("O2C", "Medical Oxygen Cylinder (D-Type)", "Oxygen Cylinders", "Portable Cylinder", 15, "Emergency Dept (ED)", "Gas Storage Room"),
        ("INF", "Smart Infusion Pump", "Infusion Pumps", "Volumetric Pump", 10, "Intensive Care (ICU)", "ICU Medication Alcove"),
        ("DEF", "Biphasic Defibrillator", "Defibrillators", "Crash Cart Defibrillator", 4, "Emergency Dept (ED)", "Resuscitation Bay"),
        ("SUC", "Portable Suction Machine", "Suction Machines", "Electric Suction Unit", 5, "Emergency Dept (ED)", "ED Procedure Bay"),
        ("ECG", "12-Lead ECG Machine", "ECG Machines", "Diagnostic Cart ECG", 3, "Cardiac Care (CCU)", "CCU Station"),
        ("WHC", "Patient Transport Wheelchair", "Wheelchairs", "Standard Folding", 10, "General Ward", "Main Lobby / Ward"),
        ("STR", "Emergency Patient Stretcher", "Patient Stretchers", "Hydraulic Gurney", 10, "Emergency Dept (ED)", "EMS Triage Bay"),
    ]

    devices_created = 0
    for prefix, base_name, cat_name, eq_type, count, dept_name, loc in specs:
        dept = _resolve_department(db, dept_name)
        for idx in range(1, count + 1):
            code = f"{prefix}-{idx:03d}"
            # Make one ventilator maintenance-overdue to demonstrate alerts cleanly.
            due_date = due_overdue if (prefix == "VENT" and idx == 5) else due_future
            dev = EquipmentDevice(
                equipment_code=code,
                name=f"{base_name} #{idx}",
                category_id=cat_map.get(cat_name),
                category=cat_name,
                equipment_type=eq_type,
                manufacturer="MedCoord Dev Seed",
                model_number=f"{prefix}-2026",
                serial_number=f"SN-{prefix}-{idx:04d}",
                department=dept.name if dept else dept_name,
                department_id=dept.id if dept else None,
                location=f"{loc} {((idx - 1) % 3) + 1}",
                purchase_date=today - timedelta(days=365),
                warranty_expiry_date=today + timedelta(days=365),
                last_maintenance_date=today - timedelta(days=60),
                maintenance_due_date=due_date,
                image_url=resolve_default_image_url(cat_name),
                usage_description=resolve_default_usage_description(cat_name),
                status=EquipmentStatus.AVAILABLE,
                is_synthetic_seed=True,
            )
            db.add(dev)
            devices_created += 1

    consumables_created = 0
    existing_cons = db.execute(
        select(func.count(ConsumableStockItem.id))
    ).scalar_one()
    if int(existing_cons) == 0:
        sample_consumables = [
            ConsumableStockItem(
                item_code="SUP-O2MASK-01",
                name="Non-Rebreather Oxygen Masks",
                category="Oxygen Supplies",
                unit="masks",
                available_quantity=12,
                minimum_stock_level=25,
                department="Emergency Dept (ED)",
                expiry_date=today + timedelta(days=20),
                supplier_name="Apex Medical Gas & Supply (Sample)",
                supplier_contact="sample-orders@example.local",
                is_synthetic_seed=True,
            ),
            ConsumableStockItem(
                item_code="SUP-VENCIR-01",
                name="Ventilator Breathing Circuits",
                category="Respiratory Consumables",
                unit="kits",
                available_quantity=18,
                minimum_stock_level=15,
                department="Intensive Care (ICU)",
                expiry_date=today + timedelta(days=180),
                supplier_name="MetroCare Supplies (Sample)",
                supplier_contact="sample-supply@example.local",
                is_synthetic_seed=True,
            ),
        ]
        for c_item in sample_consumables:
            db.add(c_item)
            consumables_created += 1

    db.add(
        OperationalActivity(
            category="Equipment",
            summary=f"Initialized {devices_created} sample dev equipment units and {consumables_created} consumable records.",
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=ActivityTone.INFO,
            actor_user_id=actor.id,
            is_synthetic_seed=True,
        )
    )
    db.commit()
    return {
        "devices_created": devices_created,
        "consumables_created": consumables_created,
    }
