"""Health-check service logic separated from HTTP route handlers."""

from app.core.config import get_settings
from app.db.session import check_database_connection
from app.schemas.health import DatabaseHealth, HealthResponse


def get_health_status() -> HealthResponse:
    """Assemble current API and PostgreSQL health state."""
    settings = get_settings()
    db_ok, error_type = check_database_connection()

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.app_name,
        environment=settings.app_env,
        database=DatabaseHealth(
            status="connected" if db_ok else "unavailable",
            error_type=error_type,
        ),
    )
