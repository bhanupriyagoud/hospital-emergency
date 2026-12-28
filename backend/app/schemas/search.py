"""Pydantic schemas for unified global PostgreSQL search results."""

from datetime import datetime
from typing import Literal
import uuid

from pydantic import BaseModel

from app.models.enums import Gender, PriorityLevel


class SearchResultItem(BaseModel):
    """Single match returned by GET /api/v1/search."""

    type: Literal["encounter", "patient", "case"]
    id: uuid.UUID
    primary_code: str
    secondary_code: str | None = None
    title: str
    subtitle: str
    department_or_zone: str
    priority: PriorityLevel | None = None
    status: str | None = None
    timestamp: datetime
    # Safe detail metadata so clicking a patient or case renders cleanly without extra hops.
    age: int | None = None
    gender: Gender | None = None
    contact_number: str | None = None
    address: str | None = None
    chief_complaint: str | None = None
    is_synthetic: bool = False


class SearchResponse(BaseModel):
    """Response payload returned by GET /api/v1/search."""

    query: str
    results: list[SearchResultItem]
    total: int
