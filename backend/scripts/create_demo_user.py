
from getpass import getpass

from sqlalchemy import select

from app.db.session import SessionLocal
from app.core.security import hash_password
from app.models.user import User
from app.models.enums import HospitalRole


USERNAME = "demo_coordinator"
EMAIL = "demo.coordinator@hospital.local"
FULL_NAME = "Demo Emergency Coordinator"


def main():
    password = getpass("Enter a password for the demo account: ")

    if len(password) < 10:
        print("Password must contain at least 10 characters.")
        return

    db = SessionLocal()

    try:
        existing = db.execute(
            select(User).where(User.username == USERNAME)
        ).scalar_one_or_none()

        if existing:
            print("Demo account already exists.")
            return

        user = User(
            username=USERNAME,
            email=EMAIL,
            full_name=FULL_NAME,
            role=HospitalRole.EMERGENCY_COORDINATOR,
            password_hash=hash_password(password),
            is_active=True,
        )

        db.add(user)
        db.commit()

        print("Demo account created successfully.")
        print("Username:", USERNAME)
        print("Email:", EMAIL)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
