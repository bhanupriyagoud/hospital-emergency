"""FastAPI authentication and role-based access control dependencies."""

from typing import Protocol

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db
from app.models.enums import HospitalRole
from app.models.user import AuthSession, User
from app.services.auth import resolve_session

ALL_STAFF_ROLES: tuple[HospitalRole, ...] = (
    HospitalRole.ADMINISTRATOR,
    HospitalRole.EMERGENCY_COORDINATOR,
    HospitalRole.PHYSICIAN,
    HospitalRole.TRIAGE_NURSE,
    HospitalRole.AMBULANCE_DISPATCHER,
    HospitalRole.SUPPLY_MANAGER,
)


def extract_session_token(request: Request) -> str | None:
    """Read opaque session token from HttpOnly cookie or Authorization header."""
    settings = get_settings()
    cookie_token = request.cookies.get(settings.session_cookie_name)
    if cookie_token:
        return cookie_token

    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        candidate = auth_header[7:].strip()
        if candidate:
            return candidate
    return None


def get_current_session(
    request: Request,
    db: Session = Depends(get_db),
) -> tuple[User, AuthSession]:
    """Require a valid, active, non-expired backend session."""
    raw_token = extract_session_token(request)
    resolved = resolve_session(db, raw_token)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required or session expired.",
        )
    return resolved


def get_current_user(
    session_pair: tuple[User, AuthSession] = Depends(get_current_session),
) -> User:
    return session_pair[0]


class RoleChecker(Protocol):
    """Typed callable returned by `require_roles` matching `_checker`."""

    def __call__(self, current_user: User = ...) -> User: ...


def require_roles(*allowed_roles: HospitalRole) -> RoleChecker:
    """Enforce backend role permissions on protected API endpoints."""

    allowed_set = set(allowed_roles)

    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient role permissions for this resource.",
            )
        return current_user

    return _checker
