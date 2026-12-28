"""Schemas for API health-check responses."""

from typing import Literal

from pydantic import BaseModel


class DatabaseHealth(BaseModel):
    """Database connectivity status returned by GET /api/health."""

    status: Literal["connected", "unavailable"]
    error_type: str | None = None


class HealthResponse(BaseModel):
    """Top-level health-check payload."""

    status: Literal["ok", "degraded"]
    service: str
    environment: str
    database: DatabaseHealth
