"""Administrator-only governance, permissions, reports, and overview API routes."""

from datetime import date

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.models.enums import HospitalRole
from app.models.user import User
from app.schemas.admin import (
    AdminOverviewResponse,
    AdminReportResponse,
    RolePermissionEntry,
    RolePermissionsMatrixResponse,
    UpdateRolePermissionsRequest,
)
from app.services.admin import (
    export_admin_report_csv,
    generate_admin_report,
    get_admin_overview,
    list_role_permissions,
    update_role_permissions,
)

router = APIRouter(prefix="/admin", tags=["Administration"])


@router.get(
    "/overview",
    response_model=AdminOverviewResponse,
    summary="Hospital Administrator real-time overview metrics (Admin only)",
)
def admin_overview(
    _current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> AdminOverviewResponse:
    return get_admin_overview(db)


@router.get(
    "/roles",
    response_model=RolePermissionsMatrixResponse,
    summary="List configurable staff role permissions matrix (Admin only)",
)
def get_role_permissions(
    _current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> RolePermissionsMatrixResponse:
    return list_role_permissions(db)


@router.put(
    "/roles/{role}",
    response_model=RolePermissionEntry,
    summary="Update permissions for a staff role (Admin only)",
)
def put_role_permissions(
    role: HospitalRole,
    payload: UpdateRolePermissionsRequest,
    current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> RolePermissionEntry:
    return update_role_permissions(db, role, payload, current_user)


@router.get(
    "/reports",
    response_model=AdminReportResponse,
    summary="Generate live PostgreSQL administrative reports (Admin only)",
)
def get_admin_report(
    report_type: str = Query(default="patients"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    _current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> AdminReportResponse:
    return generate_admin_report(db, report_type, start_date, end_date)


@router.get(
    "/reports/export",
    summary="Export an administrative report as CSV (Admin only)",
)
def export_admin_report(
    report_type: str = Query(default="patients"),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    _current_user: User = Depends(require_roles(HospitalRole.ADMINISTRATOR)),
    db: Session = Depends(get_db),
) -> Response:
    report = generate_admin_report(db, report_type, start_date, end_date)
    csv_text = export_admin_report_csv(report)
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="medcoord_{report.report_type}_report.csv"',
            "Cache-Control": "no-store",
        },
    )
