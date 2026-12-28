"""Staff Management and live Staff Availability service backed strictly by PostgreSQL `users`."""

from datetime import datetime, timezone
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.enums import (
    ActivityTone,
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.models.operations import OperationalActivity
from app.models.user import AuthSession, User
from app.schemas.staff import (
    CreateAdminAccountRequest,
    StaffMemberResponse,
    StaffRosterPageResponse,
    StaffSummaryResponse,
    StaffUpdateRequest,
)
from app.services.auth import (
    ROLE_LABELS,
    _derive_unique_username,
    _generate_unique_staff_code,
)

APPROVAL_LABELS: dict[StaffApprovalStatus, str] = {
    StaffApprovalStatus.PENDING: "Pending Approval",
    StaffApprovalStatus.APPROVED: "Approved",
    StaffApprovalStatus.REJECTED: "Rejected",
}

AVAILABILITY_LABELS: dict[StaffAvailabilityStatus, str] = {
    StaffAvailabilityStatus.ON_DUTY: "On Duty",
    StaffAvailabilityStatus.AVAILABLE: "Available",
    StaffAvailabilityStatus.ON_BREAK: "On Break",
    StaffAvailabilityStatus.OFF_DUTY: "Off Duty",
    StaffAvailabilityStatus.ON_LEAVE: "On Leave",
    StaffAvailabilityStatus.UNAVAILABLE: "Unavailable",
}

DUTY_STATUSES = (
    StaffAvailabilityStatus.ON_DUTY,
    StaffAvailabilityStatus.AVAILABLE,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _format_staff_code(user: User) -> str:
    if user.staff_code:
        return user.staff_code
    return f"STF-{str(user.id).replace('-', '')[:8].upper()}"


def _is_eligible_for_duty(user: User) -> bool:
    return user.approval_status == StaffApprovalStatus.APPROVED and user.is_active


def _to_staff_response(user: User) -> StaffMemberResponse:
    return StaffMemberResponse(
        id=user.id,
        staff_code=_format_staff_code(user),
        username=user.username,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        role_label=ROLE_LABELS.get(user.role, user.role.value),
        department=user.department,
        availability_status=user.availability_status,
        availability_label=AVAILABILITY_LABELS.get(
            user.availability_status, user.availability_status.value
        ),
        shift_details=user.shift_details,
        approval_status=user.approval_status,
        approval_label=APPROVAL_LABELS.get(
            user.approval_status, user.approval_status.value
        ),
        is_active=user.is_active,
        eligible_for_duty=_is_eligible_for_duty(user),
        approved_at=user.approved_at,
        created_at=user.created_at,
    )


def _log_staff_activity(
    db: Session,
    actor: User,
    target: User,
    summary: str,
    tone: ActivityTone = ActivityTone.INFO,
) -> None:
    db.add(
        OperationalActivity(
            category="Staff",
            summary=f"[{_format_staff_code(target)}] {summary}"[:300],
            actor_role=ROLE_LABELS.get(actor.role, actor.role.value),
            tone=tone,
            actor_user_id=actor.id,
            is_synthetic_seed=False,
        )
    )


def _revoke_user_sessions(db: Session, user_id: uuid.UUID) -> None:
    now = _utcnow()
    active_sessions = db.execute(
        select(AuthSession).where(
            AuthSession.user_id == user_id,
            AuthSession.revoked_at.is_(None),
        )
    ).scalars().all()
    for sess in active_sessions:
        sess.revoked_at = now


def list_staff_roster(
    db: Session,
    actor: User,
    *,
    department: str | None = None,
    role: HospitalRole | None = None,
    availability: StaffAvailabilityStatus | None = None,
    approval_status: StaffApprovalStatus | None = None,
    query: str | None = None,
) -> StaffRosterPageResponse:
    """List registered staff from `users` with RBAC-aware visibility."""
    is_admin = actor.role == HospitalRole.ADMINISTRATOR

    all_users = db.execute(select(User).order_by(User.created_at.desc())).scalars().all()
    visible_for_summary = (
        all_users
        if is_admin
        else [u for u in all_users if _is_eligible_for_duty(u)]
    )

    summary = StaffSummaryResponse(
        total_registered=len(visible_for_summary),
        approved_count=sum(
            1 for u in visible_for_summary if u.approval_status == StaffApprovalStatus.APPROVED
        ),
        pending_count=sum(
            1 for u in all_users if u.approval_status == StaffApprovalStatus.PENDING
        )
        if is_admin
        else 0,
        rejected_count=sum(
            1 for u in all_users if u.approval_status == StaffApprovalStatus.REJECTED
        )
        if is_admin
        else 0,
        active_count=sum(1 for u in visible_for_summary if u.is_active),
        inactive_count=sum(1 for u in all_users if not u.is_active) if is_admin else 0,
        on_duty_count=sum(
            1
            for u in visible_for_summary
            if _is_eligible_for_duty(u)
            and u.availability_status == StaffAvailabilityStatus.ON_DUTY
        ),
        available_count=sum(
            1
            for u in visible_for_summary
            if _is_eligible_for_duty(u)
            and u.availability_status == StaffAvailabilityStatus.AVAILABLE
        ),
        off_duty_count=sum(
            1
            for u in visible_for_summary
            if u.availability_status == StaffAvailabilityStatus.OFF_DUTY
        ),
        on_leave_count=sum(
            1
            for u in visible_for_summary
            if u.availability_status == StaffAvailabilityStatus.ON_LEAVE
        ),
        eligible_for_duty_count=sum(
            1 for u in visible_for_summary if _is_eligible_for_duty(u)
        ),
    )

    stmt = select(User)
    if not is_admin:
        # Non-admin views only see approved and active staff eligible for coordination.
        stmt = stmt.where(
            User.approval_status == StaffApprovalStatus.APPROVED,
            User.is_active.is_(True),
        )
    if role is not None:
        stmt = stmt.where(User.role == role)
    if availability is not None:
        stmt = stmt.where(User.availability_status == availability)
    if approval_status is not None and is_admin:
        stmt = stmt.where(User.approval_status == approval_status)
    if department and department.strip():
        if department.strip().lower() == "unassigned":
            stmt = stmt.where(or_(User.department.is_(None), User.department == ""))
        else:
            stmt = stmt.where(func.lower(User.department) == department.strip().lower())
    if query and query.strip():
        pattern = f"%{query.strip()}%"
        stmt = stmt.where(
            or_(
                User.full_name.ilike(pattern),
                User.email.ilike(pattern),
                User.username.ilike(pattern),
                User.staff_code.ilike(pattern),
                User.department.ilike(pattern),
            )
        )

    rows = db.execute(stmt.order_by(User.created_at.desc())).scalars().all()
    return StaffRosterPageResponse(
        summary=summary,
        items=[_to_staff_response(u) for u in rows],
        is_admin_view=is_admin,
    )


def _get_user_or_404(db: Session, user_id: uuid.UUID) -> User:
    target = db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Staff account not found.",
        )
    return target


def approve_staff(
    db: Session, user_id: uuid.UUID, actor: User
) -> StaffMemberResponse:
    target = _get_user_or_404(db, user_id)
    target.approval_status = StaffApprovalStatus.APPROVED
    target.approved_by_user_id = actor.id
    target.approved_at = _utcnow()
    if target.is_active and target.availability_status == StaffAvailabilityStatus.OFF_DUTY:
        target.availability_status = StaffAvailabilityStatus.AVAILABLE
    _log_staff_activity(
        db, actor, target, "Account approved for hospital duty eligibility.", ActivityTone.SUCCESS
    )
    db.commit()
    db.refresh(target)
    return _to_staff_response(target)


def reject_staff(
    db: Session, user_id: uuid.UUID, actor: User
) -> StaffMemberResponse:
    target = _get_user_or_404(db, user_id)
    if target.id == actor.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot reject their own active account.",
        )
    target.approval_status = StaffApprovalStatus.REJECTED
    target.availability_status = StaffAvailabilityStatus.UNAVAILABLE
    _log_staff_activity(
        db, actor, target, "Account rejected and removed from duty eligibility.", ActivityTone.WARNING
    )
    db.commit()
    db.refresh(target)
    return _to_staff_response(target)


def set_staff_active_state(
    db: Session, user_id: uuid.UUID, *, is_active: bool, actor: User
) -> StaffMemberResponse:
    target = _get_user_or_404(db, user_id)
    if target.id == actor.id and not is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Administrators cannot deactivate their own account.",
        )
    target.is_active = is_active
    if not is_active:
        target.availability_status = StaffAvailabilityStatus.OFF_DUTY
        _revoke_user_sessions(db, target.id)
        _log_staff_activity(
            db, actor, target, "Account deactivated and sessions revoked.", ActivityTone.WARNING
        )
    else:
        _log_staff_activity(
            db, actor, target, "Account reactivated.", ActivityTone.SUCCESS
        )
    db.commit()
    db.refresh(target)
    return _to_staff_response(target)


def update_staff_assignment(
    db: Session,
    user_id: uuid.UUID,
    payload: StaffUpdateRequest,
    actor: User,
) -> StaffMemberResponse:
    target = _get_user_or_404(db, user_id)
    data = payload.model_dump(exclude_unset=True)
    changes: list[str] = []

    if "role" in data and data["role"] is not None:
        desired_role: HospitalRole = data["role"]
        if target.id == actor.id and desired_role != HospitalRole.ADMINISTRATOR:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Administrators cannot remove their own Administrator role.",
            )
        if desired_role != target.role:
            old_label = ROLE_LABELS.get(target.role, target.role.value)
            new_label = ROLE_LABELS.get(desired_role, desired_role.value)
            target.role = desired_role
            changes.append(f"Role: {old_label} -> {new_label}")

    if "availability_status" in data and data["availability_status"] is not None:
        desired: StaffAvailabilityStatus = data["availability_status"]
        if desired in DUTY_STATUSES and not _is_eligible_for_duty(target):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    "Only approved and active staff accounts are eligible for "
                    "duty assignments (On Duty / Available)."
                ),
            )
        target.availability_status = desired
        changes.append(f"Status: {AVAILABILITY_LABELS[target.availability_status]}")

    if "department" in data:
        cleaned_dept = (data["department"] or "").strip()
        target.department = cleaned_dept or None
        changes.append(f"Dept: {target.department or 'Unassigned'}")

    if "shift_details" in data:
        cleaned_shift = (data["shift_details"] or "").strip()
        target.shift_details = cleaned_shift or None
        changes.append(f"Shift: {target.shift_details or 'Unassigned'}")

    summary_detail = ", ".join(changes) if changes else "No field changes"
    _log_staff_activity(
        db,
        actor,
        target,
        f"Updated roster assignment ({summary_detail}).",
        ActivityTone.INFO,
    )
    db.commit()
    db.refresh(target)
    return _to_staff_response(target)


def create_admin_account(
    db: Session,
    payload: CreateAdminAccountRequest,
    actor: User,
) -> StaffMemberResponse:
    """Allow an existing Administrator to provision another Administrator account."""
    email = payload.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Enter a valid email address.",
        )
    if not any(ch.isalpha() for ch in payload.temporary_password) or not any(
        ch.isdigit() for ch in payload.temporary_password
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Temporary password must contain letters and numbers.",
        )

    existing_email = db.execute(
        select(User.id).where(func.lower(User.email) == email)
    ).first()
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    username = _derive_unique_username(db, email, payload.username)
    if payload.username and username != payload.username.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken.",
        )

    new_admin = User(
        staff_code=_generate_unique_staff_code(db),
        username=username,
        email=email,
        full_name=payload.full_name.strip(),
        role=HospitalRole.ADMINISTRATOR,
        department="Administration",
        approval_status=StaffApprovalStatus.APPROVED,
        availability_status=StaffAvailabilityStatus.ON_DUTY,
        approved_by_user_id=actor.id,
        approved_at=_utcnow(),
        password_hash=hash_password(payload.temporary_password),
        must_change_password=True,
        is_active=True,
    )
    db.add(new_admin)
    db.flush()
    _log_staff_activity(
        db,
        actor,
        new_admin,
        "Provisioned additional Hospital Administrator account (first-login password change required).",
        ActivityTone.SUCCESS,
    )
    db.commit()
    db.refresh(new_admin)
    return _to_staff_response(new_admin)
