"""FastAPI application entrypoint for Hospital Emergency Resource Coordination."""

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.health import router as health_router
from app.api.v1.router import api_v1_router
from app.core.config import get_settings
from app.core.logging import configure_logging
from app.db.session import dispose_engine
from app.workers.outbox_worker import outbox_worker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and clean resource shutdown."""
    settings = get_settings()
    configure_logging(debug=settings.app_debug)
    logger.info("Starting %s (%s).", settings.app_name, settings.app_env)
    if not settings.is_db_password_configured:
        logger.warning(
            "Database credentials are not configured yet. "
            "Copy backend/.env.example to backend/.env and set POSTGRES_PASSWORD."
        )
    if settings.outbox_worker_enabled:
        outbox_worker.poll_interval_seconds = settings.outbox_poll_interval_seconds
        outbox_worker.start()
    try:
        yield
    finally:
        if settings.outbox_worker_enabled:
            await outbox_worker.stop()
        dispose_engine()
        logger.info("Shut down %s cleanly.", settings.app_name)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.app_debug,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        _request: Request,
        exc: Exception,
    ) -> JSONResponse:
        # Log only the exception type to avoid leaking credentials or patient data.
        logger.error("Unhandled server exception (%s).", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "Internal server error."},
        )

    application.include_router(health_router)
    application.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    return application


app: FastAPI = create_app()
