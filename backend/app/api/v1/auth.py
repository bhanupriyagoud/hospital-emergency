"""Version 1 authentication API routes."""

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import extract_session_token, get_current_session
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import AuthSession, User
from app.schemas.auth import (
    AuthSessionResponse,
    ChangePasswordRequest,
    LoginRequest,
    ProfileUpdateRequest,
    RegisterRequest,
    UserPublic,
)
from app.services.auth import (
    authenticate_user,
    change_own_password,
    get_default_route_for_role,
    register_user,
    revoke_session,
    to_public_user,
    update_own_profile,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new hospital staff account",
)
def register(
    payload: RegisterRequest,
    db: Session = Depends(get_db),
) -> UserPublic:
    user = register_user(db, payload)
    return to_public_user(user)


@router.post(
    "/login",
    response_model=AuthSessionResponse,
    summary="Authenticate and start a revocable server-side session",
)
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
) -> AuthSessionResponse:
    user, raw_token, session_row = authenticate_user(db, payload)
    settings = get_settings()

    expires_at = session_row.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    max_age = max(60, int((expires_at - datetime.now(timezone.utc)).total_seconds()))

    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_token,
        httponly=True,
        secure=settings.session_cookie_secure or settings.app_env == "production",
        samesite=settings.session_cookie_samesite,  # type: ignore[arg-type]
        max_age=max_age,
        path="/",
    )

    return AuthSessionResponse(
        user=to_public_user(user),
        expires_at=expires_at,
        default_route=get_default_route_for_role(user.role),
    )


@router.get(
    "/me",
    response_model=AuthSessionResponse,
    summary="Return the currently authenticated user and session expiry",
)
def get_me(
    session_pair: tuple[User, AuthSession] = Depends(get_current_session),
) -> AuthSessionResponse:
    user, session_row = session_pair
    return AuthSessionResponse(
        user=to_public_user(user),
        expires_at=session_row.expires_at,
        default_route=get_default_route_for_role(user.role),
    )


@router.patch(
    "/me",
    response_model=UserPublic,
    summary="Update the currently authenticated user's own profile",
)
def patch_me(
    payload: ProfileUpdateRequest,
    session_pair: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> UserPublic:
    user, _session_row = session_pair
    updated = update_own_profile(db, user, payload)
    return to_public_user(updated)


@router.post(
    "/change-password",
    response_model=UserPublic,
    summary="Change the authenticated user's password and clear first-login flag",
)
def change_password(
    payload: ChangePasswordRequest,
    session_pair: tuple[User, AuthSession] = Depends(get_current_session),
    db: Session = Depends(get_db),
) -> UserPublic:
    user, _session_row = session_pair
    updated = change_own_password(db, user, payload)
    return to_public_user(updated)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke the active session and clear the session cookie",
)
def logout(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
) -> Response:
    settings = get_settings()
    raw_token = extract_session_token(request)
    revoke_session(db, raw_token)
    response.delete_cookie(key=settings.session_cookie_name, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response
