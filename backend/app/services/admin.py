from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import and_, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.errors import ConflictError, DomainError, ForbiddenError, NotFoundError
from app.core.permissions import Principal
from app.core.security import hash_password
from app.models.enums import CounterStatus, TicketStatus, UserRoleName
from app.models.identity import Role, User, UserRole
from app.models.operations import AuditLog
from app.models.organization import (
    Branch,
    BusinessHour,
    Counter,
    CounterService,
    Holiday,
    Organization,
    Service,
)
from app.models.queue import Ticket
from app.schemas.admin import (
    BranchCreate,
    BranchUpdate,
    BusinessHourInput,
    CounterCreate,
    CounterUpdate,
    HolidayCreate,
    OrganizationCreate,
    OrganizationUpdate,
    QueueSettingsUpdate,
    ServiceCreate,
    ServiceUpdate,
    UserCreate,
    UserUpdate,
)
from app.services.audit import append_audit_log
from app.services.queue_common import business_date_for


class AdminService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def organization_scope(
        self, principal: Principal, organization_id: uuid.UUID | None = None
    ) -> uuid.UUID:
        """Resolve tenant scope without trusting a client supplied organization id."""
        if principal.is_super_admin:
            if organization_id is None:
                raise DomainError(
                    "ORGANIZATION_REQUIRED",
                    "Super Admin cần chọn tổ chức trước khi xem dữ liệu",
                    422,
                )
            exists = await self.session.scalar(
                select(Organization.id).where(Organization.id == organization_id)
            )
            if exists is None:
                raise NotFoundError("ORGANIZATION_NOT_FOUND", "Không tìm thấy tổ chức")
            return organization_id
        if principal.organization_id is None:
            raise ForbiddenError("ORGANIZATION_ACCESS_DENIED", "Tài khoản chưa thuộc tổ chức")
        if organization_id is not None and organization_id != principal.organization_id:
            raise ForbiddenError(
                "ORGANIZATION_ACCESS_DENIED", "Không thể truy cập tổ chức khác"
            )
        return principal.organization_id

    async def branch_for_principal(
        self,
        principal: Principal,
        branch_id: uuid.UUID,
        *,
        for_update: bool = False,
    ) -> Branch:
        statement = select(Branch).where(Branch.id == branch_id)
        if for_update:
            statement = statement.with_for_update()
        branch = await self.session.scalar(statement)
        if branch is None:
            raise NotFoundError("BRANCH_NOT_FOUND", "Không tìm thấy chi nhánh")
        if not principal.is_super_admin:
            if principal.organization_id is None or branch.organization_id != principal.organization_id:
                raise ForbiddenError(
                    "BRANCH_ACCESS_DENIED", "Không thể truy cập chi nhánh thuộc tổ chức khác"
                )
            principal.require_branch(branch.id)
        return branch

    @staticmethod
    def _limited_branch_ids(principal: Principal) -> set[uuid.UUID] | None:
        if principal.is_super_admin:
            return None
        organization_wide = any(
            grant.name == UserRoleName.ORGANIZATION_ADMIN
            and grant.organization_id == principal.organization_id
            and grant.branch_id is None
            for grant in principal.grants
        )
        if organization_wide:
            return None
        return {grant.branch_id for grant in principal.grants if grant.branch_id is not None}

    async def create_organization(
        self, principal: Principal, data: OrganizationCreate
    ) -> Organization:
        if not principal.is_super_admin:
            principal.require_any_role(UserRoleName.SUPER_ADMIN)
        async with self.session.begin():
            duplicate = await self.session.scalar(
                select(Organization.id).where(Organization.slug == data.slug)
            )
            if duplicate:
                raise ConflictError("ORGANIZATION_SLUG_EXISTS", "Slug tổ chức đã tồn tại")
            organization = Organization(id=uuid.uuid4(), **data.model_dump())
            self.session.add(organization)
            append_audit_log(
                self.session,
                action="organization.created",
                resource_type="organization",
                resource_id=organization.id,
                actor_user_id=principal.user_id,
                organization_id=organization.id,
            )
        return organization

    async def create_branch(
        self, principal: Principal, organization_id: uuid.UUID, data: BranchCreate
    ) -> Branch:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        principal.require_organization(organization_id)
        async with self.session.begin():
            organization = await self.session.get(Organization, organization_id)
            if organization is None:
                raise NotFoundError("ORGANIZATION_NOT_FOUND", "Không tìm thấy tổ chức")
            duplicate = await self.session.scalar(
                select(Branch.id).where(
                    Branch.organization_id == organization_id, Branch.slug == data.slug
                )
            )
            if duplicate:
                raise ConflictError("BRANCH_SLUG_EXISTS", "Slug chi nhánh đã tồn tại")
            branch = Branch(id=uuid.uuid4(), organization_id=organization_id, **data.model_dump())
            self.session.add(branch)
            for weekday in range(7):
                self.session.add(
                    BusinessHour(
                        id=uuid.uuid4(),
                        branch_id=branch.id,
                        weekday=weekday,
                        is_closed=weekday >= 5,
                    )
                )
            append_audit_log(
                self.session,
                action="branch.created",
                resource_type="branch",
                resource_id=branch.id,
                actor_user_id=principal.user_id,
                organization_id=organization_id,
                branch_id=branch.id,
            )
        return branch

    async def create_service(
        self, principal: Principal, organization_id: uuid.UUID, data: ServiceCreate
    ) -> Service:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        principal.require_organization(organization_id)
        async with self.session.begin():
            duplicate = await self.session.scalar(
                select(Service.id).where(
                    Service.organization_id == organization_id, Service.code == data.code
                )
            )
            if duplicate:
                raise ConflictError("SERVICE_CODE_EXISTS", "Mã dịch vụ đã tồn tại")
            service = Service(id=uuid.uuid4(), organization_id=organization_id, **data.model_dump())
            self.session.add(service)
            append_audit_log(
                self.session,
                action="service.created",
                resource_type="service",
                resource_id=service.id,
                actor_user_id=principal.user_id,
                organization_id=organization_id,
            )
        return service

    async def create_counter(
        self, principal: Principal, branch_id: uuid.UUID, data: CounterCreate
    ) -> Counter:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        async with self.session.begin():
            branch = await self.branch_for_principal(principal, branch_id)
            duplicate = await self.session.scalar(
                select(Counter.id).where(Counter.branch_id == branch_id, Counter.code == data.code)
            )
            if duplicate:
                raise ConflictError("COUNTER_CODE_EXISTS", "Mã quầy đã tồn tại")
            if data.service_ids:
                valid_services = set(
                    (
                        await self.session.scalars(
                            select(Service.id).where(
                                Service.organization_id == branch.organization_id,
                                Service.id.in_(data.service_ids),
                                Service.is_active.is_(True),
                            )
                        )
                    ).all()
                )
                if valid_services != set(data.service_ids):
                    raise ConflictError("INVALID_COUNTER_SERVICES", "Có dịch vụ không thuộc tổ chức")
            counter = Counter(id=uuid.uuid4(), branch_id=branch_id, code=data.code, name=data.name)
            self.session.add(counter)
            for service_id in data.service_ids:
                self.session.add(CounterService(counter_id=counter.id, service_id=service_id))
            append_audit_log(
                self.session,
                action="counter.created",
                resource_type="counter",
                resource_id=counter.id,
                actor_user_id=principal.user_id,
                organization_id=branch.organization_id,
                branch_id=branch_id,
            )
        return counter

    async def create_user(
        self, principal: Principal, organization_id: uuid.UUID, data: UserCreate
    ) -> User:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        principal.require_organization(organization_id)
        async with self.session.begin():
            duplicate = await self.session.scalar(
                select(User.id).where(func.lower(User.email) == data.email.lower())
            )
            if duplicate:
                raise ConflictError("EMAIL_EXISTS", "Email đã được sử dụng")
            role_name = UserRoleName(data.role)
            if role_name in {UserRoleName.BRANCH_MANAGER, UserRoleName.STAFF} and data.branch_id is None:
                raise ConflictError(
                    "BRANCH_ASSIGNMENT_REQUIRED",
                    "Vai trò quản lý chi nhánh hoặc nhân viên cần một chi nhánh",
                )
            role = await self.session.scalar(select(Role).where(Role.name == role_name))
            if role is None:
                raise ConflictError("ROLE_NOT_INITIALIZED", "Vai trò hệ thống chưa được khởi tạo")
            if data.branch_id:
                branch = await self.session.scalar(
                    select(Branch).where(
                        Branch.id == data.branch_id,
                        Branch.organization_id == organization_id,
                    )
                )
                if branch is None:
                    raise ConflictError("INVALID_BRANCH", "Chi nhánh không thuộc tổ chức")
            user = User(
                id=uuid.uuid4(),
                organization_id=organization_id,
                email=data.email.lower(),
                full_name=data.full_name,
                password_hash=hash_password(data.password),
            )
            self.session.add(user)
            assignment = UserRole(
                id=uuid.uuid4(),
                user_id=user.id,
                role_id=role.id,
                organization_id=organization_id,
                branch_id=data.branch_id,
            )
            self.session.add(assignment)
            append_audit_log(
                self.session,
                action="user.created",
                resource_type="user",
                resource_id=user.id,
                actor_user_id=principal.user_id,
                organization_id=organization_id,
                branch_id=data.branch_id,
                details={"role": data.role},
            )
        return user

    async def replace_business_hours(
        self,
        principal: Principal,
        branch_id: uuid.UUID,
        hours: list[BusinessHourInput],
    ) -> list[BusinessHour]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        if len({item.weekday for item in hours}) != len(hours):
            raise ConflictError("DUPLICATE_WEEKDAY", "Mỗi thứ chỉ được cấu hình một lần")
        for item in hours:
            if not item.is_closed and item.open_time >= item.close_time:
                raise ConflictError("INVALID_BUSINESS_HOURS", "Giờ mở cửa phải trước giờ đóng cửa")
        async with self.session.begin():
            branch = await self.branch_for_principal(principal, branch_id)
            await self.session.execute(delete(BusinessHour).where(BusinessHour.branch_id == branch_id))
            models = [
                BusinessHour(id=uuid.uuid4(), branch_id=branch_id, **item.model_dump())
                for item in hours
            ]
            self.session.add_all(models)
            append_audit_log(
                self.session,
                action="branch.business_hours_updated",
                resource_type="branch",
                resource_id=branch_id,
                actor_user_id=principal.user_id,
                organization_id=branch.organization_id,
                branch_id=branch_id,
            )
        return models

    async def create_holiday(
        self, principal: Principal, branch_id: uuid.UUID, data: HolidayCreate
    ) -> Holiday:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        if not data.is_closed and (data.open_time is None or data.close_time is None):
            raise ConflictError("INVALID_HOLIDAY_HOURS", "Ngày mở đặc biệt cần giờ mở và đóng cửa")
        if (
            not data.is_closed
            and data.open_time is not None
            and data.close_time is not None
            and data.open_time >= data.close_time
        ):
            raise ConflictError(
                "INVALID_HOLIDAY_HOURS", "Giờ mở cửa phải trước giờ đóng cửa"
            )
        async with self.session.begin():
            branch = await self.branch_for_principal(principal, branch_id)
            duplicate = await self.session.scalar(
                select(Holiday.id).where(
                    Holiday.branch_id == branch_id,
                    Holiday.holiday_date == data.holiday_date,
                )
            )
            if duplicate:
                raise ConflictError("HOLIDAY_EXISTS", "Ngày này đã được cấu hình")
            holiday = Holiday(id=uuid.uuid4(), branch_id=branch_id, **data.model_dump())
            self.session.add(holiday)
            append_audit_log(
                self.session,
                action="branch.holiday_created",
                resource_type="holiday",
                resource_id=holiday.id,
                actor_user_id=principal.user_id,
                organization_id=branch.organization_id,
                branch_id=branch_id,
            )
        return holiday

    async def list_organizations(
        self,
        principal: Principal,
        *,
        page: int,
        page_size: int,
    ) -> tuple[list[Organization], int]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        filters = []
        if not principal.is_super_admin:
            if principal.organization_id is None:
                raise ForbiddenError("ORGANIZATION_ACCESS_DENIED", "Tài khoản chưa thuộc tổ chức")
            filters.append(Organization.id == principal.organization_id)
        total = int(
            await self.session.scalar(select(func.count(Organization.id)).where(*filters)) or 0
        )
        items = list(
            (
                await self.session.scalars(
                    select(Organization)
                    .where(*filters)
                    .order_by(Organization.name)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return items, total

    async def update_organization(
        self,
        principal: Principal,
        organization_id: uuid.UUID,
        data: OrganizationUpdate,
    ) -> Organization:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        async with self.session.begin():
            scoped_id = await self.organization_scope(principal, organization_id)
            item = await self.session.get(Organization, scoped_id, with_for_update=True)
            if item is None:
                raise NotFoundError("ORGANIZATION_NOT_FOUND", "Không tìm thấy tổ chức")
            changes = data.model_dump(exclude_unset=True)
            if "slug" in changes:
                duplicate = await self.session.scalar(
                    select(Organization.id).where(
                        Organization.slug == changes["slug"], Organization.id != item.id
                    )
                )
                if duplicate is not None:
                    raise ConflictError("ORGANIZATION_SLUG_EXISTS", "Slug tổ chức đã tồn tại")
            if "active" in changes:
                item.is_active = changes.pop("active")
            for key, value in changes.items():
                setattr(item, key, value)
            append_audit_log(
                self.session,
                action="organization.updated",
                resource_type="organization",
                resource_id=item.id,
                actor_user_id=principal.user_id,
                organization_id=item.id,
                details={"fields": sorted(data.model_fields_set)},
            )
        return item

    async def list_branches(
        self,
        principal: Principal,
        *,
        organization_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Branch], int]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        filters = []
        if not (principal.is_super_admin and organization_id is None):
            scoped_id = await self.organization_scope(principal, organization_id)
            filters.append(Branch.organization_id == scoped_id)
        limited = self._limited_branch_ids(principal)
        if limited is not None:
            filters.append(Branch.id.in_(limited))
        total = int(await self.session.scalar(select(func.count(Branch.id)).where(*filters)) or 0)
        items = list(
            (
                await self.session.scalars(
                    select(Branch)
                    .where(*filters)
                    .options(selectinload(Branch.business_hours))
                    .order_by(Branch.name)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).unique().all()
        )
        return items, total

    async def update_branch(
        self, principal: Principal, branch_id: uuid.UUID, data: BranchUpdate
    ) -> Branch:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        async with self.session.begin():
            item = await self.branch_for_principal(principal, branch_id, for_update=True)
            changes = data.model_dump(exclude_unset=True)
            if "slug" in changes:
                duplicate = await self.session.scalar(
                    select(Branch.id).where(
                        Branch.organization_id == item.organization_id,
                        Branch.slug == changes["slug"],
                        Branch.id != item.id,
                    )
                )
                if duplicate is not None:
                    raise ConflictError("BRANCH_SLUG_EXISTS", "Slug chi nhánh đã tồn tại")
            if "active" in changes:
                item.is_active = changes.pop("active")
            for key, value in changes.items():
                setattr(item, key, value)
            append_audit_log(
                self.session,
                action="branch.updated",
                resource_type="branch",
                resource_id=item.id,
                actor_user_id=principal.user_id,
                organization_id=item.organization_id,
                branch_id=item.id,
                details={"fields": sorted(data.model_fields_set)},
            )
        return item

    async def list_services(
        self,
        principal: Principal,
        *,
        organization_id: uuid.UUID | None,
        branch_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Service], int, uuid.UUID | None, dict[uuid.UUID, int]]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        if branch_id is not None:
            branch = await self.branch_for_principal(principal, branch_id)
            scoped_id = branch.organization_id
            if organization_id is not None and organization_id != scoped_id:
                raise ForbiddenError(
                    "ORGANIZATION_ACCESS_DENIED", "Chi nhánh không thuộc tổ chức đã chọn"
                )
        elif principal.is_super_admin and organization_id is None:
            scoped_id = None
        else:
            scoped_id = await self.organization_scope(principal, organization_id)
        filters = [] if scoped_id is None else [Service.organization_id == scoped_id]
        total = int(await self.session.scalar(select(func.count(Service.id)).where(*filters)) or 0)
        items = list(
            (
                await self.session.scalars(
                    select(Service)
                    .where(*filters)
                    .order_by(Service.name)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        ticket_filters = [Ticket.status == TicketStatus.WAITING]
        if scoped_id is not None:
            ticket_filters.append(Ticket.organization_id == scoped_id)
        if branch_id is not None:
            ticket_filters.append(Ticket.branch_id == branch_id)
        else:
            limited = self._limited_branch_ids(principal)
            if limited is not None:
                ticket_filters.append(Ticket.branch_id.in_(limited))
        waiting_rows = await self.session.execute(
            select(Ticket.service_id, func.count(Ticket.id))
            .where(*ticket_filters)
            .group_by(Ticket.service_id)
        )
        waiting = {service_id: int(count) for service_id, count in waiting_rows}
        return items, total, branch_id, waiting

    async def update_service(
        self, principal: Principal, service_id: uuid.UUID, data: ServiceUpdate
    ) -> Service:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        async with self.session.begin():
            item = await self.session.get(Service, service_id, with_for_update=True)
            if item is None:
                raise NotFoundError("SERVICE_NOT_FOUND", "Không tìm thấy dịch vụ")
            await self.organization_scope(principal, item.organization_id)
            changes = data.model_dump(exclude_unset=True)
            if "code" in changes:
                duplicate = await self.session.scalar(
                    select(Service.id).where(
                        Service.organization_id == item.organization_id,
                        Service.code == changes["code"],
                        Service.id != item.id,
                    )
                )
                if duplicate is not None:
                    raise ConflictError("SERVICE_CODE_EXISTS", "Mã dịch vụ đã tồn tại")
            if "estimated_service_minutes" in changes:
                item.estimated_minutes = changes.pop("estimated_service_minutes")
            if "active" in changes:
                item.is_active = changes.pop("active")
            for key, value in changes.items():
                setattr(item, key, value)
            append_audit_log(
                self.session,
                action="service.updated",
                resource_type="service",
                resource_id=item.id,
                actor_user_id=principal.user_id,
                organization_id=item.organization_id,
                details={"fields": sorted(data.model_fields_set)},
            )
        return item

    async def list_counters(
        self,
        principal: Principal,
        *,
        organization_id: uuid.UUID | None,
        branch_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Counter], int]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        filters = []
        if branch_id is not None:
            branch = await self.branch_for_principal(principal, branch_id)
            if organization_id is not None and organization_id != branch.organization_id:
                raise ForbiddenError(
                    "ORGANIZATION_ACCESS_DENIED", "Chi nhánh không thuộc tổ chức đã chọn"
                )
            filters.append(Counter.branch_id == branch_id)
        else:
            if not (principal.is_super_admin and organization_id is None):
                scoped_id = await self.organization_scope(principal, organization_id)
                filters.append(Branch.organization_id == scoped_id)
            limited = self._limited_branch_ids(principal)
            if limited is not None:
                filters.append(Counter.branch_id.in_(limited))
        base = (
            select(Counter)
            .join(Branch, Branch.id == Counter.branch_id)
            .where(*filters)
            .options(selectinload(Counter.services))
        )
        total = int(
            await self.session.scalar(
                select(func.count(Counter.id))
                .select_from(Counter)
                .join(Branch, Branch.id == Counter.branch_id)
                .where(*filters)
            )
            or 0
        )
        items = list(
            (
                await self.session.scalars(
                    base.order_by(Branch.name, Counter.name)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).all()
        )
        return items, total

    async def update_counter(
        self, principal: Principal, counter_id: uuid.UUID, data: CounterUpdate
    ) -> Counter:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        async with self.session.begin():
            item = await self.session.get(Counter, counter_id, with_for_update=True)
            if item is None:
                raise NotFoundError("COUNTER_NOT_FOUND", "Không tìm thấy quầy")
            branch = await self.branch_for_principal(principal, item.branch_id)
            changes = data.model_dump(exclude_unset=True)
            service_ids = changes.pop("service_ids", None)
            if "code" in changes:
                duplicate = await self.session.scalar(
                    select(Counter.id).where(
                        Counter.branch_id == item.branch_id,
                        Counter.code == changes["code"],
                        Counter.id != item.id,
                    )
                )
                if duplicate is not None:
                    raise ConflictError("COUNTER_CODE_EXISTS", "Mã quầy đã tồn tại")
            if "status" in changes:
                raw_status = changes.pop("status")
                requested_status = (
                    CounterStatus.AVAILABLE if raw_status == "open" else CounterStatus(raw_status)
                )
                if requested_status == CounterStatus.BUSY:
                    raise ConflictError(
                        "INVALID_COUNTER_STATUS",
                        "Trạng thái bận chỉ được cập nhật bởi quy trình phục vụ",
                    )
                if requested_status in {CounterStatus.CLOSED, CounterStatus.PAUSED}:
                    active_ticket = await self.session.scalar(
                        select(Ticket.id).where(
                            Ticket.counter_id == item.id,
                            Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]),
                        )
                    )
                    if active_ticket is not None:
                        raise ConflictError(
                            "COUNTER_HAS_ACTIVE_TICKET",
                            "Cần hoàn tất hoặc chuyển vé hiện tại trước khi đóng quầy",
                        )
                item.status = requested_status
            if "active" in changes:
                item.is_active = changes.pop("active")
            if service_ids is not None:
                valid_services = set(
                    (
                        await self.session.scalars(
                            select(Service.id).where(
                                Service.organization_id == branch.organization_id,
                                Service.id.in_(service_ids),
                                Service.is_active.is_(True),
                            )
                        )
                    ).all()
                )
                if valid_services != set(service_ids):
                    raise ConflictError(
                        "INVALID_COUNTER_SERVICES", "Có dịch vụ không thuộc tổ chức"
                    )
                await self.session.execute(
                    delete(CounterService).where(CounterService.counter_id == item.id)
                )
                for service_id in dict.fromkeys(service_ids):
                    self.session.add(
                        CounterService(counter_id=item.id, service_id=service_id)
                    )
            for key, value in changes.items():
                setattr(item, key, value)
            append_audit_log(
                self.session,
                action="counter.updated",
                resource_type="counter",
                resource_id=item.id,
                actor_user_id=principal.user_id,
                organization_id=branch.organization_id,
                branch_id=branch.id,
                details={"fields": sorted(data.model_fields_set)},
            )
        refreshed = await self.session.scalar(
            select(Counter)
            .where(Counter.id == counter_id)
            .options(selectinload(Counter.services))
            .execution_options(populate_existing=True)
        )
        assert refreshed is not None
        return refreshed

    async def list_users(
        self,
        principal: Principal,
        *,
        organization_id: uuid.UUID | None,
        page: int,
        page_size: int,
    ) -> tuple[list[User], int]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        filters = []
        if not (principal.is_super_admin and organization_id is None):
            scoped_id = await self.organization_scope(principal, organization_id)
            filters.append(User.organization_id == scoped_id)
        total = int(await self.session.scalar(select(func.count(User.id)).where(*filters)) or 0)
        items = list(
            (
                await self.session.scalars(
                    select(User)
                    .where(*filters)
                    .options(selectinload(User.role_assignments).selectinload(UserRole.role))
                    .order_by(User.full_name, User.email)
                    .offset((page - 1) * page_size)
                    .limit(page_size)
                )
            ).unique().all()
        )
        return items, total

    async def update_user(
        self, principal: Principal, user_id: uuid.UUID, data: UserUpdate
    ) -> User:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        async with self.session.begin():
            item = await self.session.scalar(
                select(User)
                .where(User.id == user_id)
                .options(selectinload(User.role_assignments).selectinload(UserRole.role))
                .with_for_update()
            )
            if item is None or item.organization_id is None:
                raise NotFoundError("USER_NOT_FOUND", "Không tìm thấy tài khoản")
            await self.organization_scope(principal, item.organization_id)
            changes = data.model_dump(exclude_unset=True)
            roles = changes.pop("roles", None)
            branch_ids = changes.pop("branch_ids", None)
            if "active" in changes:
                item.is_active = changes.pop("active")
            for key, value in changes.items():
                setattr(item, key, value)

            if roles is not None or branch_ids is not None:
                role_names = roles or list(
                    dict.fromkeys(assignment.role.name.value for assignment in item.role_assignments)
                )
                assigned_branches = set(
                    branch_ids
                    if branch_ids is not None
                    else [
                        assignment.branch_id
                        for assignment in item.role_assignments
                        if assignment.branch_id is not None
                    ]
                )
                branch_roles = {
                    name
                    for name in role_names
                    if name in {UserRoleName.BRANCH_MANAGER.value, UserRoleName.STAFF.value}
                }
                if branch_roles and not assigned_branches:
                    raise ConflictError(
                        "BRANCH_ASSIGNMENT_REQUIRED",
                        "Vai trò quản lý chi nhánh hoặc nhân viên cần ít nhất một chi nhánh",
                    )
                if assigned_branches:
                    valid_branch_ids = set(
                        (
                            await self.session.scalars(
                                select(Branch.id).where(
                                    Branch.organization_id == item.organization_id,
                                    Branch.id.in_(assigned_branches),
                                )
                            )
                        ).all()
                    )
                    if valid_branch_ids != assigned_branches:
                        raise ForbiddenError(
                            "BRANCH_ACCESS_DENIED", "Có chi nhánh không thuộc tổ chức"
                        )
                enum_names = [UserRoleName(name) for name in role_names]
                role_rows = list(
                    (
                        await self.session.scalars(select(Role).where(Role.name.in_(enum_names)))
                    ).all()
                )
                by_name = {role.name.value: role for role in role_rows}
                if set(by_name) != set(role_names):
                    raise ConflictError("ROLE_NOT_INITIALIZED", "Vai trò hệ thống chưa được khởi tạo")
                await self.session.execute(delete(UserRole).where(UserRole.user_id == item.id))
                for role_name in role_names:
                    role = by_name[role_name]
                    targets: set[uuid.UUID | None]
                    if role_name == UserRoleName.ORGANIZATION_ADMIN.value:
                        targets = {None}
                    else:
                        targets = set(assigned_branches)
                    for branch_id in targets:
                        self.session.add(
                            UserRole(
                                id=uuid.uuid4(),
                                user_id=item.id,
                                role_id=role.id,
                                organization_id=item.organization_id,
                                branch_id=branch_id,
                            )
                        )
            append_audit_log(
                self.session,
                action="user.updated",
                resource_type="user",
                resource_id=item.id,
                actor_user_id=principal.user_id,
                organization_id=item.organization_id,
                details={"fields": sorted(data.model_fields_set)},
            )
        refreshed = await self.session.scalar(
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.role_assignments).selectinload(UserRole.role))
            .execution_options(populate_existing=True)
        )
        assert refreshed is not None
        return refreshed

    async def queue_settings(
        self, principal: Principal, branch_id: uuid.UUID
    ) -> Branch:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        return await self.branch_for_principal(principal, branch_id)

    async def update_queue_settings(
        self,
        principal: Principal,
        branch_id: uuid.UUID,
        data: QueueSettingsUpdate,
    ) -> Branch:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        async with self.session.begin():
            branch = await self.branch_for_principal(principal, branch_id, for_update=True)
            changes = data.model_dump(exclude_unset=True)
            if "daily_ticket_limit" in changes:
                branch.max_daily_tickets = changes.pop("daily_ticket_limit")
            for key, value in changes.items():
                if value is not None:
                    setattr(branch, key, value)
            append_audit_log(
                self.session,
                action="branch.queue_settings_updated",
                resource_type="branch",
                resource_id=branch.id,
                actor_user_id=principal.user_id,
                organization_id=branch.organization_id,
                branch_id=branch.id,
                details={"fields": sorted(data.model_fields_set)},
            )
        return branch

    async def list_business_hours(
        self, principal: Principal, branch_id: uuid.UUID
    ) -> list[BusinessHour]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        await self.branch_for_principal(principal, branch_id)
        return list(
            (
                await self.session.scalars(
                    select(BusinessHour)
                    .where(BusinessHour.branch_id == branch_id)
                    .order_by(BusinessHour.weekday)
                )
            ).all()
        )

    async def list_holidays(
        self, principal: Principal, branch_id: uuid.UUID
    ) -> list[Holiday]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        await self.branch_for_principal(principal, branch_id)
        return list(
            (
                await self.session.scalars(
                    select(Holiday)
                    .where(Holiday.branch_id == branch_id)
                    .order_by(Holiday.holiday_date.desc())
                )
            ).all()
        )

    async def report_overview(
        self,
        principal: Principal,
        *,
        organization_id: uuid.UUID | None,
        branch_id: uuid.UUID | None,
        days: int,
    ) -> dict:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        if branch_id is not None:
            branch = await self.branch_for_principal(principal, branch_id)
            scoped_id = branch.organization_id
            if organization_id is not None and organization_id != scoped_id:
                raise ForbiddenError(
                    "ORGANIZATION_ACCESS_DENIED", "Chi nhánh không thuộc tổ chức đã chọn"
                )
        elif principal.is_super_admin and organization_id is None:
            scoped_id = None
        else:
            scoped_id = await self.organization_scope(principal, organization_id)

        now = datetime.now(UTC)
        report_day = business_date_for(branch, now) if branch_id is not None else now.date()
        first_day = report_day - timedelta(days=days - 1)
        date_filters = [Ticket.business_date >= first_day, Ticket.business_date <= report_day]
        base_filters = []
        if scoped_id is not None:
            base_filters.append(Ticket.organization_id == scoped_id)
        if branch_id is not None:
            base_filters.append(Ticket.branch_id == branch_id)
        else:
            limited = self._limited_branch_ids(principal)
            if limited is not None:
                base_filters.append(Ticket.branch_id.in_(limited))

        waiting_now = int(
            await self.session.scalar(
                select(func.count(Ticket.id)).where(
                    *base_filters, Ticket.status == TicketStatus.WAITING
                )
            )
            or 0
        )
        served_today = int(
            await self.session.scalar(
                select(func.count(Ticket.id)).where(
                    *base_filters,
                    Ticket.status == TicketStatus.COMPLETED,
                    Ticket.business_date == report_day,
                )
            )
            or 0
        )
        average_wait_seconds = float(
            await self.session.scalar(
                select(func.avg(func.extract("epoch", Ticket.called_at - Ticket.issued_at))).where(
                    *base_filters,
                    *date_filters,
                    Ticket.called_at.is_not(None),
                )
            )
            or 0
        )

        counter_filters = []
        if scoped_id is not None:
            counter_filters.append(Branch.organization_id == scoped_id)
        if branch_id is not None:
            counter_filters.append(Counter.branch_id == branch_id)
        else:
            limited = self._limited_branch_ids(principal)
            if limited is not None:
                counter_filters.append(Counter.branch_id.in_(limited))
        open_counters = int(
            await self.session.scalar(
                select(func.count(Counter.id))
                .select_from(Counter)
                .join(Branch, Branch.id == Counter.branch_id)
                .where(
                    *counter_filters,
                    Counter.is_active.is_(True),
                    Counter.status.in_([CounterStatus.AVAILABLE, CounterStatus.BUSY]),
                )
            )
            or 0
        )

        day_expr = Ticket.business_date
        trend_rows = (
            await self.session.execute(
                select(
                    day_expr.label("day"),
                    func.count(Ticket.id).label("issued"),
                    func.count(Ticket.id)
                    .filter(Ticket.status == TicketStatus.COMPLETED)
                    .label("completed"),
                    func.avg(func.extract("epoch", Ticket.called_at - Ticket.issued_at))
                    .filter(Ticket.called_at.is_not(None))
                    .label("wait_seconds"),
                )
                .where(*base_filters, *date_filters)
                .group_by(day_expr)
                .order_by(day_expr)
            )
        ).all()
        by_day = {
            row.day: {
                "issued": int(row.issued or 0),
                "completed": int(row.completed or 0),
                "average_wait_minutes": round(float(row.wait_seconds or 0) / 60, 2),
            }
            for row in trend_rows
        }
        trend = []
        for offset in range(days):
            current_day = first_day + timedelta(days=offset)
            values = by_day.get(
                current_day,
                {"issued": 0, "completed": 0, "average_wait_minutes": 0.0},
            )
            trend.append({"label": current_day.isoformat(), **values})

        ticket_join_parts = [Ticket.counter_id == Counter.id, *date_filters]
        if scoped_id is not None:
            ticket_join_parts.append(Ticket.organization_id == scoped_id)
        ticket_join = and_(*ticket_join_parts)
        if branch_id is not None:
            ticket_join = and_(ticket_join, Ticket.branch_id == branch_id)
        counter_rows = (
            await self.session.execute(
                select(
                    Counter.name,
                    func.count(Ticket.id)
                    .filter(Ticket.status == TicketStatus.COMPLETED)
                    .label("served"),
                    func.avg(
                        func.extract("epoch", Ticket.completed_at - Ticket.service_started_at)
                    )
                    .filter(Ticket.status == TicketStatus.COMPLETED)
                    .label("service_seconds"),
                )
                .select_from(Counter)
                .join(Branch, Branch.id == Counter.branch_id)
                .outerjoin(Ticket, ticket_join)
                .where(*counter_filters)
                .group_by(Counter.id, Counter.name)
                .order_by(func.count(Ticket.id).desc(), Counter.name)
            )
        ).all()
        counters = [
            {
                "name": row.name,
                "served": int(row.served or 0),
                "average_service_minutes": round(float(row.service_seconds or 0) / 60, 2),
            }
            for row in counter_rows
        ]
        return {
            "waiting_now": waiting_now,
            "served_today": served_today,
            "average_wait_minutes": round(average_wait_seconds / 60, 2),
            "open_counters": open_counters,
            "trend": trend,
            "counters": counters,
        }

    async def set_active(
        self,
        principal: Principal,
        resource_type: str,
        resource_id: uuid.UUID,
        is_active: bool,
    ) -> None:
        mapping = {
            "organization": Organization,
            "branch": Branch,
            "service": Service,
            "counter": Counter,
            "user": User,
        }
        model_type = mapping.get(resource_type)
        if model_type is None:
            raise NotFoundError("RESOURCE_TYPE_NOT_FOUND", "Loại tài nguyên không hợp lệ")
        if resource_type in {"organization", "service", "user"}:
            principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN)
        else:
            principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        async with self.session.begin():
            resource = await self.session.get(model_type, resource_id, with_for_update=True)
            if resource is None:
                raise NotFoundError("RESOURCE_NOT_FOUND")
            organization_id = (
                resource.id
                if resource_type == "organization"
                else getattr(resource, "organization_id", None)
            )
            branch_id = resource.id if resource_type == "branch" else getattr(resource, "branch_id", None)
            if resource_type == "organization":
                await self.organization_scope(principal, resource.id)
            elif resource_type == "branch":
                branch = await self.branch_for_principal(principal, resource.id)
                organization_id = branch.organization_id
            elif resource_type == "counter":
                branch = await self.branch_for_principal(principal, resource.branch_id)
                organization_id = branch.organization_id
            elif organization_id is not None:
                await self.organization_scope(principal, organization_id)
            resource.is_active = is_active
            append_audit_log(
                self.session,
                action=f"{resource_type}.{'activated' if is_active else 'deactivated'}",
                resource_type=resource_type,
                resource_id=resource_id,
                actor_user_id=principal.user_id,
                organization_id=organization_id,
                branch_id=branch_id,
            )

    async def dashboard(
        self,
        principal: Principal,
        organization_id: uuid.UUID,
        branch_id: uuid.UUID | None,
        target_date: date,
    ) -> dict:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        principal.require_organization(organization_id)
        if branch_id:
            principal.require_branch(branch_id)
        filters = [Ticket.organization_id == organization_id, Ticket.business_date == target_date]
        if branch_id:
            filters.append(Ticket.branch_id == branch_id)
        else:
            limited = self._limited_branch_ids(principal)
            if limited is not None:
                filters.append(Ticket.branch_id.in_(limited))
        row = (
            await self.session.execute(
                select(
                    func.count(Ticket.id).filter(Ticket.status == TicketStatus.WAITING),
                    func.count(Ticket.id).filter(Ticket.status == TicketStatus.SERVING),
                    func.count(Ticket.id).filter(Ticket.status == TicketStatus.COMPLETED),
                    func.count(Ticket.id).filter(Ticket.status == TicketStatus.CANCELLED),
                    func.avg(func.extract("epoch", Ticket.called_at - Ticket.issued_at)).filter(
                        Ticket.called_at.is_not(None)
                    ),
                    func.avg(
                        func.extract("epoch", Ticket.completed_at - Ticket.service_started_at)
                    ).filter(Ticket.completed_at.is_not(None)),
                ).where(*filters)
            )
        ).one()
        hourly = (
            await self.session.execute(
                select(
                    func.to_char(Ticket.issued_at, "HH24:00").label("hour"),
                    func.count(Ticket.id),
                )
                .where(*filters)
                .group_by("hour")
                .order_by("hour")
            )
        ).all()
        services = (
            await self.session.execute(
                select(Service.name, func.count(Ticket.id))
                .join(Ticket, Ticket.service_id == Service.id)
                .where(*filters)
                .group_by(Service.name)
                .order_by(func.count(Ticket.id).desc())
            )
        ).all()
        return {
            "generated_at": datetime.now(UTC),
            "waiting_now": int(row[0] or 0),
            "serving_now": int(row[1] or 0),
            "completed_today": int(row[2] or 0),
            "cancelled_today": int(row[3] or 0),
            "average_wait_minutes": round(float(row[4] or 0) / 60, 2),
            "average_service_minutes": round(float(row[5] or 0) / 60, 2),
            "tickets_by_hour": [{"hour": hour, "count": int(count)} for hour, count in hourly],
            "tickets_by_service": [
                {"service": service, "count": int(count)} for service, count in services
            ],
        }

    async def ticket_history(
        self,
        principal: Principal,
        branch_id: uuid.UUID,
        status: TicketStatus | None,
        page: int,
        page_size: int,
    ) -> tuple[list[Ticket], int]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        await self.branch_for_principal(principal, branch_id)
        filters = [Ticket.branch_id == branch_id]
        if status is not None:
            filters.append(Ticket.status == status)
        total = int(await self.session.scalar(select(func.count(Ticket.id)).where(*filters)) or 0)
        rows = await self.session.scalars(
            select(Ticket)
            .where(*filters)
            .options(joinedload(Ticket.service), joinedload(Ticket.counter))
            .order_by(Ticket.issued_at.desc(), Ticket.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(rows.all()), total

    async def audit_logs(
        self,
        principal: Principal,
        organization_id: uuid.UUID | None,
        *,
        branch_id: uuid.UUID | None,
        limit: int,
        offset: int,
    ) -> tuple[list[AuditLog], int]:
        principal.require_any_role(UserRoleName.ORGANIZATION_ADMIN, UserRoleName.BRANCH_MANAGER)
        if branch_id is not None:
            branch = await self.branch_for_principal(principal, branch_id)
            scoped_id = branch.organization_id
            if organization_id is not None and organization_id != scoped_id:
                raise ForbiddenError(
                    "ORGANIZATION_ACCESS_DENIED", "Chi nhánh không thuộc tổ chức đã chọn"
                )
        elif principal.is_super_admin and organization_id is None:
            scoped_id = None
        else:
            scoped_id = await self.organization_scope(principal, organization_id)
        filters = [] if scoped_id is None else [AuditLog.organization_id == scoped_id]
        if branch_id is not None:
            filters.append(AuditLog.branch_id == branch_id)
        else:
            limited = self._limited_branch_ids(principal)
            if limited is not None:
                filters.append(AuditLog.branch_id.in_(limited))
        total = int(
            await self.session.scalar(select(func.count(AuditLog.id)).where(*filters)) or 0
        )
        items = list(
            (
                await self.session.scalars(
                    select(AuditLog)
                    .where(*filters)
                    .order_by(AuditLog.created_at.desc())
                    .offset(offset)
                    .limit(limit)
                )
            ).all()
        )
        return items, total

