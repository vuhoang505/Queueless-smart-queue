from __future__ import annotations

import uuid
from datetime import date, datetime, time

from pydantic import AliasChoices, BaseModel, EmailStr, Field, field_validator
from app.models.enums import TicketStatus


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)
    timezone: str = "Asia/Ho_Chi_Minh"


class BranchCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    slug: str = Field(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=80)
    address: str = Field(default="", max_length=500)
    timezone: str = "Asia/Ho_Chi_Minh"
    phone: str | None = Field(default=None, max_length=30)
    queue_day_rollover: time = time(0, 0)
    max_daily_tickets: int | None = Field(default=None, gt=0)


class ServiceCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_-]+$", max_length=40)
    name: str = Field(min_length=2, max_length=160)
    description: str = Field(default="", max_length=1000)
    prefix: str = Field(pattern=r"^[A-Z0-9]{1,4}$")
    estimated_minutes: int = Field(default=10, ge=1, le=480)
    daily_limit: int | None = Field(default=None, gt=0)
    default_priority: int = Field(default=0, ge=0, le=100)
    allow_cancellation: bool = True


class CounterCreate(BaseModel):
    code: str = Field(pattern=r"^[A-Z0-9_-]+$", max_length=30)
    name: str = Field(min_length=1, max_length=100)
    service_ids: list[uuid.UUID] = []


class UserCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    password: str = Field(min_length=12, max_length=256)
    role: str
    branch_id: uuid.UUID | None = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        allowed = {"organization_admin", "branch_manager", "staff"}
        if value not in allowed:
            raise ValueError("role is not assignable")
        return value


class BusinessHourInput(BaseModel):
    weekday: int = Field(ge=0, le=6)
    open_time: time = time(8, 0)
    close_time: time = time(17, 0)
    is_closed: bool = Field(
        default=False,
        validation_alias=AliasChoices("is_closed", "closed"),
    )


class HolidayCreate(BaseModel):
    holiday_date: date
    name: str = Field(min_length=2, max_length=160)
    is_closed: bool = True
    open_time: time | None = None
    close_time: time | None = None


class DashboardOverview(BaseModel):
    generated_at: datetime
    waiting_now: int
    serving_now: int
    completed_today: int
    cancelled_today: int
    average_wait_minutes: float
    average_service_minutes: float
    tickets_by_hour: list[dict[str, int | str]]
    tickets_by_service: list[dict[str, int | str]]


class AuditLogView(BaseModel):
    id: uuid.UUID
    action: str
    resource_type: str
    resource_id: str | None
    actor_user_id: uuid.UUID | None
    branch_id: uuid.UUID | None
    details: dict
    created_at: datetime


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    slug: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        max_length=80,
    )
    active: bool | None = None


class BranchUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    slug: str | None = Field(
        default=None,
        pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
        max_length=80,
    )
    address: str | None = Field(default=None, max_length=500)
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    phone: str | None = Field(default=None, max_length=30)
    active: bool | None = None


class ServiceUpdate(BaseModel):
    code: str | None = Field(default=None, pattern=r"^[A-Z0-9_-]+$", max_length=40)
    name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    prefix: str | None = Field(default=None, pattern=r"^[A-Z0-9]{1,4}$")
    estimated_service_minutes: int | None = Field(default=None, ge=1, le=480)
    default_priority: int = Field(default=0, ge=0, le=100)
    active: bool | None = None


class CounterUpdate(BaseModel):
    code: str | None = Field(default=None, pattern=r"^[A-Z0-9_-]+$", max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    status: str | None = Field(default=None, pattern=r"^(open|available|busy|paused|closed)$")
    active: bool | None = None
    service_ids: list[uuid.UUID] | None = None


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    active: bool | None = None
    roles: list[str] | None = None
    branch_ids: list[uuid.UUID] | None = None

    @field_validator("roles")
    @classmethod
    def validate_roles(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        allowed = {"organization_admin", "branch_manager", "staff"}
        if not value or any(item not in allowed for item in value):
            raise ValueError("roles contains a role that is not assignable")
        return list(dict.fromkeys(value))


class QueueSettingsUpdate(BaseModel):
    daily_ticket_limit: int | None = Field(default=None, ge=1)
    cancellation_cutoff_minutes: int | None = Field(default=None, ge=0, le=1440)
    priority_enabled: bool | None = None
    near_turn_threshold: int | None = Field(default=None, ge=1, le=100)
    notification_enabled: bool | None = None
    queue_day_rollover: time | None = None


class QueueSettingsView(BaseModel):
    branch_id: uuid.UUID
    daily_ticket_limit: int | None
    cancellation_cutoff_minutes: int
    priority_enabled: bool
    near_turn_threshold: int
    notification_enabled: bool
    queue_day_rollover: time


class OrganizationView(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    active: bool


class BranchView(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    address: str
    timezone: str
    phone: str | None
    is_open: bool
    today_hours: str | None = None
    active: bool


class ServiceView(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID | None = None
    name: str
    prefix: str
    description: str | None
    estimated_service_minutes: int
    default_priority: int
    waiting_count: int = 0
    active: bool


class CounterView(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    name: str
    code: str
    status: str
    active: bool
    current_ticket: dict | None = None
    service_ids: list[uuid.UUID] = []


class UserView(BaseModel):
    id: uuid.UUID
    organization_id: uuid.UUID | None
    email: EmailStr
    full_name: str
    active: bool
    roles: list[str]
    branch_ids: list[uuid.UUID]
    last_login_at: datetime | None


class BusinessHourView(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    weekday: int
    open_time: time
    close_time: time
    closed: bool


class HolidayView(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    date: date
    name: str
    closed: bool


class DashboardReportView(BaseModel):
    waiting_now: int
    served_today: int
    average_wait_minutes: float
    open_counters: int
    trend: list[dict[str, int | float | str]]
    counters: list[dict[str, int | float | str]]


class AdminTicketView(BaseModel):
    id: uuid.UUID
    display_number: str
    status: TicketStatus
    service_name: str
    counter_name: str | None
    issued_at: datetime
    called_at: datetime | None
    completed_at: datetime | None

