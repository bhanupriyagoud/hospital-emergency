"""Authenticated global search endpoint backed by PostgreSQL."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import ALL_STAFF_ROLES, require_roles
from app.db.session import get_db
from app.models.user import User
from app.schemas.search import SearchResponse
from app.services.search import search_records

router = APIRouter(tags=["Search"])


@router.get(
    "/search",
    response_model=SearchResponse,
    summary="Search real patients, encounters, and emergency cases",
)
def global_search(
    q: str = Query(..., min_length=1, max_length=120),
    limit: int = Query(default=12, ge=1, le=50),
    current_user: User = Depends(require_roles(*ALL_STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> SearchResponse:
    return search_records(db, query=q, limit=limit, actor=current_user)
