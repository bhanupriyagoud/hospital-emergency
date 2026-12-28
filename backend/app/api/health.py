"""Unversioned operational health-check endpoint."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.schemas.health import HealthResponse
from app.services.health import get_health_status

router = APIRouter(tags=["Health"])


@router.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Check API and PostgreSQL health",
)
def health_check() -> JSONResponse:
    """Return HTTP 200 when API and DB are ready, or 503 when DB is unavailable."""
    health = get_health_status()
    http_status = (
        status.HTTP_200_OK
        if health.status == "ok"
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=http_status, content=health.model_dump())
