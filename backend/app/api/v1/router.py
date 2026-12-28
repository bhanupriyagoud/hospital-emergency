"""Aggregate router for /api/v1 endpoints."""

from fastapi import APIRouter

from app.api.v1.admin import router as admin_router
from app.api.v1.assistant import router as assistant_router
from app.api.v1.auth import router as auth_router
from app.api.v1.beds import router as beds_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.documents import router as documents_router
from app.api.v1.equipment import router as equipment_router
from app.api.v1.patients import router as patients_router
from app.api.v1.realtime import router as realtime_router
from app.api.v1.resource_bundles import router as resource_bundles_router
from app.api.v1.search import router as search_router
from app.api.v1.staff import router as staff_router
from app.api.v1.transfers import router as transfers_router

api_v1_router = APIRouter()
api_v1_router.include_router(admin_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(transfers_router)
api_v1_router.include_router(dashboard_router)
api_v1_router.include_router(patients_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(beds_router)
api_v1_router.include_router(resource_bundles_router)
api_v1_router.include_router(realtime_router)
api_v1_router.include_router(equipment_router)
api_v1_router.include_router(staff_router)
api_v1_router.include_router(search_router)
api_v1_router.include_router(assistant_router)


@api_v1_router.get("/", tags=["Meta"], summary="API v1 metadata")
def api_v1_root() -> dict[str, str]:
    """Return basic metadata confirming the versioned API prefix is active."""
    return {
        "version": "v1",
        "status": "ready",
    }
