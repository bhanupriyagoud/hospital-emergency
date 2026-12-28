"""Atomic multi-resource bundle hold & reservation models (MED-03, MED-04, MED-05)."""

from datetime import datetime, timezone
import uuid

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.enums import ResourceHoldStatus


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ResourceBundle(Base):
    """Represents an atomic bed + equipment + qualified staff reservation bundle."""

    __tablename__ = "resource_bundles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    bundle_code: Mapped[str] = mapped_column(
        String(40), unique=True, index=True, nullable=False
    )
    encounter_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("encounters.id", ondelete="CASCADE"), index=True, nullable=False
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("patients.id", ondelete="CASCADE"), index=True, nullable=False
    )
    department: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    required_bed_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    required_equipment_categories: Mapped[str | None] = mapped_column(String(240), nullable=True)
    required_staff_role: Mapped[str | None] = mapped_column(String(60), nullable=True)
    status: Mapped[ResourceHoldStatus] = mapped_column(
        Enum(ResourceHoldStatus, name="resource_hold_status", native_enum=False),
        index=True,
        nullable=False,
        default=ResourceHoldStatus.HELD,
    )
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    cancelled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    expired_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    notes: Mapped[str | None] = mapped_column(String(300), nullable=True)

    items: Mapped[list["ResourceBundleItem"]] = relationship(
        back_populates="bundle",
        cascade="all, delete-orphan",
    )


class ResourceBundleItem(Base):
    """Individual locked resource reservation inside a ResourceBundle.

    A partial unique index enforces at the database level that no resource
    (`bed`, `equipment`, or `staff`) may have more than one active reservation.
    """

    __tablename__ = "resource_bundle_items"
    __table_args__ = (
        Index(
            "uq_active_resource_reservation",
            "resource_type",
            "resource_id",
            unique=True,
            postgresql_where=text("is_active = true"),
            sqlite_where=text("is_active = 1"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    bundle_id: Mapped[uuid.UUID] = mapped_column(
        Uuid,
        ForeignKey("resource_bundles.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    resource_type: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    resource_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True, nullable=False)
    resource_code: Mapped[str] = mapped_column(String(60), nullable=False)
    resource_label: Mapped[str] = mapped_column(String(160), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
    released_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    bundle: Mapped[ResourceBundle] = relationship(back_populates="items")
