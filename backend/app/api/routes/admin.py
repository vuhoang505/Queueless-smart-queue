from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_principal
from app.core.database import get_db
from app.core.permissions import Principal
from app.models.enums import TicketStatus, UserRoleName
from app.schemas.admin import (
    AdminTicketView,
    AuditLogView,
    BranchCreate,
    BranchUpdate,
    BranchView,
    BusinessHourView,
    BusinessHourInput,
    CounterCreate,
    CounterUpdate,
    CounterView,
    DashboardOverview,
    DashboardReportView,
    HolidayCreate,
    HolidayView,
    OrganizationCreate,
    OrganizationUpdate,
    OrganizationView,
    QueueSettingsUpdate,
    QueueSettingsView,
    ServiceCreate,
    ServiceUpdate,
    ServiceView,
    UserCreate,
    UserUpdate,
    UserView,
)
from app.schemas.common import MessageResponse, Page
from app.services.admin import AdminService
from app.services.queue_common import business_date_for
from app.services.reports import ReportService

router = APIRouter(prefix="/admin", tags=["Quản trị"])


def organization_view(item) -> OrganizationView:
    return OrganizationView(id=item.id, name=item.name, slug=item.slug, active=item.is_active)


def branch_view(item) -> BranchView:
    return BranchView(
        id=item.id,
        organization_id=item.organization_id,
        name=item.name,
        address=item.address,
        timezone=item.timezone,
        phone=item.phone,
        is_open=item.is_active,
        active=item.is_active,
    )


def service_view(
    item, branch_id: uuid.UUID | None = None, waiting_count: int = 0
) -> ServiceView:
    return ServiceView(
        id=item.id,
        branch_id=branch_id,
        name=item.name,
        prefix=item.prefix,
        description=item.description,
        estimated_service_minutes=item.estimated_minutes,
        default_priority=item.default_priority,
        waiting_count=waiting_count,
        active=item.is_active,
    )


def counter_view(item) -> CounterView:
    status_value = item.status.value
    if status_value == "available":
        status_value = "open"
    return CounterView(
        id=item.id,
        branch_id=item.branch_id,
        name=item.name,
        code=item.code,
        status=status_value,
        active=item.is_active,
        service_ids=[assignment.service_id for assignment in item.services],
    )


def user_view(item) -> UserView:
    return UserView(
        id=item.id,
        organization_id=item.organization_id,
        email=item.email,
        full_name=item.full_name,
        active=item.is_active,
        roles=list(
            dict.fromkeys(assignment.role.name.value for assignment in item.role_assignments)
        ),
        branch_ids=list(
            dict.fromkeys(
                assignment.branch_id
                for assignment in item.role_assignments
                if assignment.branch_id is not None
            )
        ),
        last_login_at=item.last_login_at,
    )


def queue_settings_view(item) -> QueueSettingsView:
    return QueueSettingsView(
        branch_id=item.id,
        daily_ticket_limit=item.max_daily_tickets,
        cancellation_cutoff_minutes=item.cancellation_cutoff_minutes,
        priority_enabled=item.priority_enabled,
        near_turn_threshold=item.near_turn_threshold,
        notification_enabled=item.notification_enabled,
        queue_day_rollover=item.queue_day_rollover,
    )


def business_hour_view(item) -> BusinessHourView:
    return BusinessHourView(
        id=item.id,
        branch_id=item.branch_id,
        weekday=item.weekday,
        open_time=item.open_time,
        close_time=item.close_time,
        closed=item.is_closed,
    )


def holiday_view(item) -> HolidayView:
    return HolidayView(
        id=item.id,
        branch_id=item.branch_id,
        date=item.holiday_date,
        name=item.name,
        closed=item.is_closed,
    )


@router.get("/organizations", response_model=Page[OrganizationView])
async def list_organizations(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[OrganizationView]:
    items, total = await AdminService(session).list_organizations(
        principal, page=page, page_size=page_size
    )
    return Page(
        items=[organization_view(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/organizations/{organization_id}", response_model=OrganizationView)
async def patch_organization(
    organization_id: uuid.UUID,
    data: OrganizationUpdate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> OrganizationView:
    return organization_view(
        await AdminService(session).update_organization(principal, organization_id, data)
    )


@router.get("/branches", response_model=Page[BranchView])
async def list_branches(
    organization_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[BranchView]:
    items, total = await AdminService(session).list_branches(
        principal,
        organization_id=organization_id,
        page=page,
        page_size=page_size,
    )
    return Page(
        items=[branch_view(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/branches/{branch_id}", response_model=BranchView)
async def patch_branch(
    branch_id: uuid.UUID,
    data: BranchUpdate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> BranchView:
    return branch_view(await AdminService(session).update_branch(principal, branch_id, data))


@router.get("/services", response_model=Page[ServiceView])
async def list_services(
    organization_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[ServiceView]:
    items, total, response_branch_id, waiting = await AdminService(session).list_services(
        principal,
        organization_id=organization_id,
        branch_id=branch_id,
        page=page,
        page_size=page_size,
    )
    return Page(
        items=[service_view(item, response_branch_id, waiting.get(item.id, 0)) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/services/{service_id}", response_model=ServiceView)
async def patch_service(
    service_id: uuid.UUID,
    data: ServiceUpdate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> ServiceView:
    return service_view(await AdminService(session).update_service(principal, service_id, data))


@router.get("/counters", response_model=Page[CounterView])
async def list_counters(
    organization_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[CounterView]:
    items, total = await AdminService(session).list_counters(
        principal,
        organization_id=organization_id,
        branch_id=branch_id,
        page=page,
        page_size=page_size,
    )
    return Page(
        items=[counter_view(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/counters/{counter_id}", response_model=CounterView)
async def patch_counter(
    counter_id: uuid.UUID,
    data: CounterUpdate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> CounterView:
    return counter_view(await AdminService(session).update_counter(principal, counter_id, data))


@router.get("/users", response_model=Page[UserView])
async def list_users(
    organization_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[UserView]:
    items, total = await AdminService(session).list_users(
        principal,
        organization_id=organization_id,
        page=page,
        page_size=page_size,
    )
    return Page(
        items=[user_view(item) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/users/{user_id}", response_model=UserView)
async def patch_user(
    user_id: uuid.UUID,
    data: UserUpdate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> UserView:
    return user_view(await AdminService(session).update_user(principal, user_id, data))


@router.post("/organizations", status_code=status.HTTP_201_CREATED)
async def create_organization(
    data: OrganizationCreate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> dict:
    item = await AdminService(session).create_organization(principal, data)
    return {"id": item.id, "name": item.name, "slug": item.slug}


@router.post("/organizations/{organization_id}/branches", status_code=status.HTTP_201_CREATED)
async def create_branch(
    organization_id: uuid.UUID,
    data: BranchCreate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> dict:
    item = await AdminService(session).create_branch(principal, organization_id, data)
    return {"id": item.id, "name": item.name, "slug": item.slug}


@router.post(
    "/organizations/{organization_id}/services",
    status_code=status.HTTP_201_CREATED,
    response_model=ServiceView,
)
async def create_service(
    organization_id: uuid.UUID,
    data: ServiceCreate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> ServiceView:
    item = await AdminService(session).create_service(principal, organization_id, data)
    return service_view(item)


@router.post("/branches/{branch_id}/counters", status_code=status.HTTP_201_CREATED)
async def create_counter(
    branch_id: uuid.UUID,
    data: CounterCreate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> dict:
    item = await AdminService(session).create_counter(principal, branch_id, data)
    return {"id": item.id, "code": item.code, "name": item.name, "status": item.status}


@router.post("/organizations/{organization_id}/users", status_code=status.HTTP_201_CREATED)
async def create_user(
    organization_id: uuid.UUID,
    data: UserCreate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> dict:
    item = await AdminService(session).create_user(principal, organization_id, data)
    return {"id": item.id, "email": item.email, "full_name": item.full_name}


@router.get("/branches/{branch_id}/settings", response_model=QueueSettingsView)
async def get_queue_settings(
    branch_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> QueueSettingsView:
    return queue_settings_view(await AdminService(session).queue_settings(principal, branch_id))


@router.patch("/branches/{branch_id}/settings", response_model=QueueSettingsView)
async def patch_queue_settings(
    branch_id: uuid.UUID,
    data: QueueSettingsUpdate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> QueueSettingsView:
    return queue_settings_view(
        await AdminService(session).update_queue_settings(principal, branch_id, data)
    )


@router.get("/branches/{branch_id}/business-hours", response_model=list[BusinessHourView])
async def get_business_hours(
    branch_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[BusinessHourView]:
    items = await AdminService(session).list_business_hours(principal, branch_id)
    return [business_hour_view(item) for item in items]


@router.put("/branches/{branch_id}/business-hours", response_model=list[BusinessHourView])
async def business_hours(
    branch_id: uuid.UUID,
    data: list[BusinessHourInput],
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[BusinessHourView]:
    items = await AdminService(session).replace_business_hours(principal, branch_id, data)
    return [business_hour_view(item) for item in items]


@router.get("/branches/{branch_id}/holidays", response_model=list[HolidayView])
async def list_holidays(
    branch_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[HolidayView]:
    items = await AdminService(session).list_holidays(principal, branch_id)
    return [holiday_view(item) for item in items]


@router.post("/branches/{branch_id}/holidays", status_code=status.HTTP_201_CREATED)
async def create_holiday(
    branch_id: uuid.UUID,
    data: HolidayCreate,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> dict:
    item = await AdminService(session).create_holiday(principal, branch_id, data)
    return {"id": item.id, "date": item.holiday_date, "name": item.name, "is_closed": item.is_closed}


@router.put("/{resource_type}/{resource_id}/active", response_model=MessageResponse)
async def set_active(
    resource_type: str,
    resource_id: uuid.UUID,
    is_active: bool,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await AdminService(session).set_active(principal, resource_type, resource_id, is_active)
    return MessageResponse(message="Đã cập nhật trạng thái")


@router.get("/reports/overview", response_model=DashboardReportView)
async def report_overview(
    range: str = Query(default="7d", pattern="^(7d|30d|90d)$"),
    organization_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> DashboardReportView:
    days = int(range.removesuffix("d"))
    data = await AdminService(session).report_overview(
        principal,
        organization_id=organization_id,
        branch_id=branch_id,
        days=days,
    )
    return DashboardReportView(**data)


@router.get("/dashboard", response_model=DashboardOverview)
async def dashboard(
    organization_id: uuid.UUID,
    branch_id: uuid.UUID | None = None,
    target_date: date = Query(default_factory=date.today),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> DashboardOverview:
    data = await AdminService(session).dashboard(principal, organization_id, branch_id, target_date)
    return DashboardOverview(**data)


@router.get("/branches/{branch_id}/tickets", response_model=Page[AdminTicketView])
async def list_branch_tickets(
    branch_id: uuid.UUID,
    ticket_status: TicketStatus | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[AdminTicketView]:
    tickets, total = await AdminService(session).ticket_history(
        principal, branch_id, ticket_status, page, page_size
    )
    return Page(
        items=[
            AdminTicketView(
                id=ticket.id,
                display_number=ticket.display_number,
                status=ticket.status,
                service_name=ticket.service.name,
                counter_name=ticket.counter.name if ticket.counter else None,
                issued_at=ticket.issued_at,
                called_at=ticket.called_at,
                completed_at=ticket.completed_at,
            )
            for ticket in tickets
        ],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/audit-logs", response_model=Page[AuditLogView])
async def audit_logs(
    organization_id: uuid.UUID | None = None,
    branch_id: uuid.UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[AuditLogView]:
    items, total = await AdminService(session).audit_logs(
        principal,
        organization_id,
        branch_id=branch_id,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return Page(
        items=[AuditLogView.model_validate(item, from_attributes=True) for item in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/reports/export")
async def export_report(
    organization_id: uuid.UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    range: str = Query(default="7d", pattern="^(7d|30d|90d)$"),
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    branch_id: uuid.UUID | None = None,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Response:
    principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
    admin = AdminService(session)
    today = datetime.now(UTC).date()
    if branch_id is not None:
        branch = await admin.branch_for_principal(principal, branch_id)
        today = business_date_for(branch)
        scoped_organization_id = branch.organization_id
        if organization_id is not None and organization_id != scoped_organization_id:
            from app.core.errors import ForbiddenError

            raise ForbiddenError(
                "ORGANIZATION_ACCESS_DENIED", "Chi nhánh không thuộc tổ chức đã chọn"
            )
    else:
        limited = admin._limited_branch_ids(principal)
        if limited is not None:
            from app.core.errors import DomainError

            raise DomainError(
                "BRANCH_REQUIRED",
                "Tài khoản giới hạn theo chi nhánh cần chọn chi nhánh khi xuất báo cáo",
                422,
            )
        scoped_organization_id = (
            None
            if principal.is_super_admin and organization_id is None
            else await admin.organization_scope(principal, organization_id)
        )
    resolved_end = end_date or today
    resolved_start = start_date or (resolved_end - timedelta(days=int(range[:-1]) - 1))
    if resolved_start > resolved_end or (resolved_end - resolved_start).days >= 366:
        from app.core.errors import DomainError

        raise DomainError("INVALID_REPORT_RANGE", "Khoảng báo cáo phải hợp lệ và tối đa 366 ngày", 422)
    reports = ReportService(session)
    if format == "xlsx":
        content = await reports.xlsx_bytes(
            principal, scoped_organization_id, resolved_start, resolved_end, branch_id
        )
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = "queueless-report.xlsx"
    else:
        content = await reports.csv_bytes(
            principal, scoped_organization_id, resolved_start, resolved_end, branch_id
        )
        media_type = "text/csv; charset=utf-8"
        filename = "queueless-report.csv"
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

