"""Pydantic schemas for authentication and session responses."""

from datetime import datetime
import uuid

from pydantic import BaseModel, Field, field_validator

from app.models.enums import (
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)


class RegisterRequest(BaseModel):
    """Account registration payload."""

    full_name: str = Field(min_length=2, max_length=160)
    email: str = Field(min_length=5, max_length=255)
    username: str | None = Field(default=None, min_length=3, max_length=80)
    role: HospitalRole
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email_shape(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@")[-1]:
            raise ValueError("Enter a valid email address.")
        return cleaned

    @field_validator("full_name")
    @classmethod
    def strip_full_name(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(
            ch.isdigit() for ch in value
        ):
            raise ValueError("Password must include at least one letter and one number.")
        return value


class LoginRequest(BaseModel):
    """Credential login payload."""

    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    remember_me: bool = False

    @field_validator("identifier")
    @classmethod
    def strip_identifier(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Username or email is required.")
        return cleaned


class UserPublic(BaseModel):
    """Safe user profile returned to the frontend (never includes password hash)."""

    id: uuid.UUID
    staff_code: str | None = None
    username: str
    email: str
    full_name: str
    role: HospitalRole
    role_label: str
    department: str | None = None
    approval_status: StaffApprovalStatus = StaffApprovalStatus.APPROVED
    availability_status: StaffAvailabilityStatus = StaffAvailabilityStatus.OFF_DUTY
    shift_details: str | None = None
    is_active: bool
    must_change_password: bool = False
    created_at: datetime


class ChangePasswordRequest(BaseModel):
    """Self-service password change payload (used on first login or voluntarily)."""

    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_new_password(cls, value: str) -> str:
        if not any(ch.isalpha() for ch in value) or not any(ch.isdigit() for ch in value):
            raise ValueError("New password must include at least one letter and one number.")
        return value


class ProfileUpdateRequest(BaseModel):
    """Self-service profile update payload (strictly forbids role or privilege changes)."""

    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    department: str | None = Field(default=None, max_length=120)
    shift_details: str | None = Field(default=None, max_length=120)

    @field_validator("full_name")
    @classmethod
    def clean_optional_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned


class AuthSessionResponse(BaseModel):
    """Response returned by login and /auth/me endpoints."""

    user: UserPublic
    expires_at: datetime
    default_route: str = "/dashboard"
