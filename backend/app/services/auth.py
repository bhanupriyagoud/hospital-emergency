"""Authentication, session lifecycle, and role-labeling services."""

from datetime import datetime, timedelta, timezone
import re
import secrets

from fastapi import HTTPException, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import (
    generate_session_token,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.models.enums import (
    ActivityTone,
    HospitalRole,
    SELF_REGISTERABLE_ROLES,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.models.operations import OperationalActivity
from app.models.user import AuthSession, User
from app.schemas.auth import (
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    UserPublic,
)

ROLE_LABELS: dict[HospitalRole, str] = {
    HospitalRole.EMERGENCY_COORDINATOR: "Emergency Coordinator",
    HospitalRole.PHYSICIAN: "Physician / Attending",
    HospitalRole.TRIAGE_NURSE: "Triage Nurse",
    HospitalRole.AMBULANCE_DISPATCHER: "Ambulance Dispatcher",
    HospitalRole.SUPPLY_MANAGER: "Supply Manager",
    HospitalRole.ADMINISTRATOR: "Hospital Administrator",
    HospitalRole.PATIENT: "Patient",
}

ROLE_DEFAULT_ROUTES: dict[HospitalRole, str] = {
    HospitalRole.ADMINISTRATOR: "/admin",
    HospitalRole.EMERGENCY_COORDINATOR: "/dashboard",
    HospitalRole.PHYSICIAN: "/patient-queue",
    HospitalRole.TRIAGE_NURSE: "/emergency-intake",
    HospitalRole.AMBULANCE_DISPATCHER: "/patient-transfers",
    HospitalRole.SUPPLY_MANAGER: "/equipment-management",
    HospitalRole.PATIENT: "/login",
}


def get_default_route_for_role(role: HospitalRole) -> str:
    """Return the landing route assigned to a hospital staff role."""
    return ROLE_DEFAULT_ROUTES.get(role, "/dashboard")


def to_public_user(user: User) -> UserPublic:
    return UserPublic(
        id=user.id,
        staff_code=user.staff_code,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        role_label=ROLE_LABELS.get(user.role, user.role.value),
        department=user.department,
        approval_status=user.approval_status,
        availability_status=user.availability_status,
        shift_details=user.shift_details,
        is_active=user.is_active,
        must_change_password=bool(user.must_change_password),
        created_at=user.created_at,
    )


def _generate_unique_staff_code(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    for _ in range(12):
        candidate = f"STF-{year}-{secrets.token_hex(2).upper()}"
        exists = db.execute(
            select(User.id).where(User.staff_code == candidate)
        ).first()
        if exists is None:
            return candidate
    return f"STF-{year}-{secrets.token_hex(4).upper()}"


def _derive_unique_username(db: Session, email: str, requested: str | None) -> str:
    base_raw = (requested or email.split("@")[0]).strip().lower()
    base = re.sub(r"[^a-z0-9._-]+", "", base_raw)[:64] or "user"
    candidate = base
    suffix = 1

    while (
        db.execute(
            select(User.id).where(func.lower(User.username) == candidate)
        ).first()
        is not None
    ):
        suffix += 1
        candidate = f"{base[:58]}{suffix}"

    return candidate


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Create a new hospital staff account with a salted scrypt password hash."""
    if payload.role not in SELF_REGISTERABLE_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                "Administrator accounts cannot be self-registered and require "
                "an authorized approval process."
            ),
        )

    settings = get_settings()
    allowed_domains = settings.staff_email_domains
    if allowed_domains:
        email_domain = payload.email.lower().rsplit("@", 1)[-1]
        if email_domain not in allowed_domains:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    "Staff registration requires an authorized hospital email domain."
                ),
            )

    existing_email = db.execute(
        select(User.id).where(func.lower(User.email) == payload.email.lower())
    ).first()
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    username = _derive_unique_username(db, payload.email, payload.username)
    if payload.username and username != payload.username.strip().lower():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="That username is already taken.",
        )

    try:
        user = User(
            staff_code=_generate_unique_staff_code(db),
            username=username,
            email=payload.email.lower(),
            full_name=payload.full_name,
            role=payload.role,
            approval_status=StaffApprovalStatus.PENDING,
            availability_status=StaffAvailabilityStatus.OFF_DUTY,
            password_hash=hash_password(payload.password),
            is_active=True,
        )
        db.add(user)
        db.flush()

        db.add(
            OperationalActivity(
                category="Staff",
                summary=(
                    f"New staff account {user.staff_code} registered with role "
                    f"{ROLE_LABELS[user.role]} (pending approval)."
                ),
                actor_role=ROLE_LABELS[user.role],
                tone=ActivityTone.INFO,
                actor_user_id=user.id,
                is_synthetic_seed=False,
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email or username already exists.",
        ) from exc

    db.refresh(user)
    return user


def authenticate_user(db: Session, payload: LoginRequest) -> tuple[User, str, AuthSession]:
    """Verify credentials and issue a persisted revocable session token."""
    identifier = payload.identifier.strip().lower()
    user = db.execute(
        select(User).where(
            or_(
                func.lower(User.email) == identifier,
                func.lower(User.username) == identifier,
            )
        )
    ).scalar_one_or_none()

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Account not found. Please register before signing in.",
        )

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This staff account is inactive. Please contact an administrator.",
        )

    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )

    settings = get_settings()
    ttl = (
        timedelta(days=settings.session_remember_days)
        if payload.remember_me
        else timedelta(hours=settings.session_ttl_hours)
    )
    raw_token = generate_session_token()
    session_row = AuthSession(
        user_id=user.id,
        token_hash=hash_session_token(raw_token),
        remember_me=payload.remember_me,
        expires_at=datetime.now(timezone.utc) + ttl,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)
    return user, raw_token, session_row


def resolve_session(db: Session, raw_token: str | None) -> tuple[User, AuthSession] | None:
    """Resolve an active, non-expired, non-revoked session from its raw token."""
    if not raw_token:
        return None

    token_hash = hash_session_token(raw_token)
    session_row = db.execute(
        select(AuthSession).where(AuthSession.token_hash == token_hash)
    ).scalar_one_or_none()
    if session_row is None or session_row.revoked_at is not None:
        return None

    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at <= datetime.now(timezone.utc):
        return None

    user = db.execute(select(User).where(User.id == session_row.user_id)).scalar_one_or_none()
    if user is None or not user.is_active:
        return None

    return user, session_row


def revoke_session(db: Session, raw_token: str | None) -> None:
    """Revoke a session token row if present."""
    if not raw_token:
        return
    token_hash = hash_session_token(raw_token)
    session_row = db.execute(
        select(AuthSession).where(AuthSession.token_hash == token_hash)
    ).scalar_one_or_none()
    if session_row is not None and session_row.revoked_at is None:
        session_row.revoked_at = datetime.now(timezone.utc)
        db.commit()


def update_own_profile(
    db: Session,
    current_user: User,
    payload: ProfileUpdateRequest,
) -> User:
    """Update only the authenticated user's own safe profile fields."""
    data = payload.model_dump(exclude_unset=True)
    if "full_name" in data and data["full_name"] is not None:
        current_user.full_name = data["full_name"]
    if "department" in data:
        cleaned_dept = (data["department"] or "").strip()
        current_user.department = cleaned_dept or None
    if "shift_details" in data:
        cleaned_shift = (data["shift_details"] or "").strip()
        current_user.shift_details = cleaned_shift or None

    db.add(
        OperationalActivity(
            category="Staff",
            summary=f"Staff member {current_user.staff_code or current_user.username} updated their profile.",
            actor_role=ROLE_LABELS.get(current_user.role, current_user.role.value),
            tone=ActivityTone.INFO,
            actor_user_id=current_user.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(current_user)
    return current_user


def change_own_password(
    db: Session,
    current_user: User,
    payload: ChangePasswordRequest,
) -> User:
    """Verify current password, update hash, clear must_change_password, and audit."""
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Current password is incorrect.",
        )
    if payload.new_password == payload.current_password:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from your current password.",
        )

    current_user.password_hash = hash_password(payload.new_password)
    current_user.must_change_password = False
    db.add(
        OperationalActivity(
            category="Auth",
            summary=f"Staff member {current_user.staff_code or current_user.username} changed their password.",
            actor_role=ROLE_LABELS.get(current_user.role, current_user.role.value),
            tone=ActivityTone.SUCCESS,
            actor_user_id=current_user.id,
            is_synthetic_seed=False,
        )
    )
    db.commit()
    db.refresh(current_user)
    return current_user
