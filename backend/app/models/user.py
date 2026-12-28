"""User account and server-side authentication session models."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    String,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import (
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    """Registered hospital personnel account."""

    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    staff_code: Mapped[str | None] = mapped_column(
        String(32), unique=True, index=True, nullable=True
    )
    username: Mapped[str] = mapped_column(
        String(80), unique=True, index=True, nullable=False
    )
    email: Mapped[str] = mapped_column(
        String(255), unique=True, index=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[HospitalRole] = mapped_column(
        Enum(HospitalRole, name="hospital_role", native_enum=False),
        nullable=False,
    )
    department: Mapped[str | None] = mapped_column(
        String(120), index=True, nullable=True
    )
    approval_status: Mapped[StaffApprovalStatus] = mapped_column(
        Enum(StaffApprovalStatus, name="staff_approval_status", native_enum=False),
        index=True,
        nullable=False,
        default=StaffApprovalStatus.PENDING,
    )
    availability_status: Mapped[StaffAvailabilityStatus] = mapped_column(
        Enum(StaffAvailabilityStatus, name="staff_availability_status", native_enum=False),
        index=True,
        nullable=False,
        default=StaffAvailabilityStatus.OFF_DUTY,
    )
    shift_details: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    must_change_password: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, onupdate=_utcnow, nullable=False
    )

    sessions: Mapped[list["AuthSession"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
    )


class AuthSession(Base):
    """Revocable server-side session storing only SHA-256 hash of cookie token."""

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    remember_me: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )

    user: Mapped[User] = relationship(back_populates="sessions")
