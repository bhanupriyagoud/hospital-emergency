"""Authenticated MedCoord AI Doctor Assistant API routes."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.assistant import (
    AssistantChatRequest,
    AssistantResponse,
    AssistantStatusResponse,
    AssistantSuggestion,
    PageContext,
)
from app.services.assistant_service import get_assistant_status, handle_assistant_chat
from app.services.assistant_suggestions import get_contextual_suggestions

router = APIRouter(prefix="/assistant", tags=["AI Assistant"])


@router.get(
    "/status",
    response_model=AssistantStatusResponse,
    summary="Check whether the AI assistant uses LLM or fallback mode",
)
def assistant_status(
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
) -> AssistantStatusResponse:
    return get_assistant_status()


@router.get(
    "/suggestions",
    response_model=list[AssistantSuggestion],
    summary="Get contextual clickable assistant suggestions for a page",
)
def assistant_suggestions(
    page: PageContext = Query(default="dashboard"),
    _current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
) -> list[AssistantSuggestion]:
    return get_contextual_suggestions(page)


@router.post(
    "/chat",
    response_model=AssistantResponse,
    summary="Send a natural-language operations query to the AI Doctor Assistant",
)
def assistant_chat(
    payload: AssistantChatRequest,
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> AssistantResponse:
    return handle_assistant_chat(db, current_user, payload)
