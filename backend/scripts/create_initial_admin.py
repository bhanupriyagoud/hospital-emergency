r"""Secure one-time CLI script to bootstrap the first Hospital Administrator account.

Usage (from backend/):
    .\.venv\Scripts\python.exe -m scripts.create_initial_admin

Optional environment variables (for non-interactive automation):
    INITIAL_ADMIN_USERNAME, INITIAL_ADMIN_EMAIL, INITIAL_ADMIN_NAME, INITIAL_ADMIN_PASSWORD

Refuses to run if any Hospital Administrator account already exists.
Sets must_change_password=True so the administrator must change the password on first login.
"""

from getpass import getpass
import os
import sys

from sqlalchemy import func, select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.enums import (
    ActivityTone,
    HospitalRole,
    StaffApprovalStatus,
    StaffAvailabilityStatus,
)
from app.models.operations import OperationalActivity
from app.models.user import User
from app.services.auth import _generate_unique_staff_code


def _validate_password(password: str) -> str | None:
    if len(password) < 12:
        return "Administrator password must be at least 12 characters long."
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        return "Administrator password must contain both letters and numbers."
    return None


def main() -> int:
    db = SessionLocal()
    try:
        existing_admin = db.execute(
            select(User).where(User.role == HospitalRole.ADMINISTRATOR).limit(1)
        ).scalar_one_or_none()
        if existing_admin is not None:
            print(
                f"Initial Hospital Administrator already exists ({existing_admin.email}). "
                "Create additional administrators from inside the Admin portal."
            )
            return 1

        full_name = (
            os.getenv("INITIAL_ADMIN_NAME")
            or input("Administrator full name [Hospital Administrator]: ").strip()
            or "Hospital Administrator"
        )
        username = (
            os.getenv("INITIAL_ADMIN_USERNAME")
            or input("Administrator username [hospital_admin]: ").strip()
            or "hospital_admin"
        ).lower()
        email = (
            os.getenv("INITIAL_ADMIN_EMAIL")
            or input("Administrator email: ").strip()
        ).lower()

        if "@" not in email or "." not in email.split("@")[-1]:
            print("A valid administrator email address is required.")
            return 1

        duplicate = db.execute(
            select(User).where(
                (func.lower(User.email) == email) | (func.lower(User.username) == username)
            )
        ).scalar_one_or_none()
        if duplicate is not None:
            print("A user with that email or username already exists.")
            return 1

        env_password = os.getenv("INITIAL_ADMIN_PASSWORD")
        if env_password is not None:
            password = env_password
        else:
            password = getpass("Initial administrator password (min 12 chars): ")
            confirm = getpass("Confirm password: ")
            if password != confirm:
                print("Passwords do not match.")
                return 1

        pw_error = _validate_password(password)
        if pw_error:
            print(pw_error)
            return 1

        admin_user = User(
            staff_code=_generate_unique_staff_code(db),
            username=username,
            email=email,
            full_name=full_name,
            role=HospitalRole.ADMINISTRATOR,
            department="Administration",
            approval_status=StaffApprovalStatus.APPROVED,
            availability_status=StaffAvailabilityStatus.ON_DUTY,
            password_hash=hash_password(password),
            must_change_password=True,
            is_active=True,
        )
        db.add(admin_user)
        db.flush()
        db.add(
            OperationalActivity(
                category="Admin",
                summary=f"Initial Hospital Administrator account {admin_user.staff_code} bootstrapped.",
                actor_role="System Bootstrap",
                tone=ActivityTone.SUCCESS,
                actor_user_id=admin_user.id,
                is_synthetic_seed=False,
            )
        )
        db.commit()

        print("Initial Hospital Administrator created successfully.")
        print(f"Staff ID : {admin_user.staff_code}")
        print(f"Username : {admin_user.username}")
        print(f"Email    : {admin_user.email}")
        print("Role     : Hospital Administrator (administrator)")
        print("NOTE     : Password change will be required on first login.")
        return 0
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
