from __future__ import annotations

import uuid
from datetime import date, datetime, time

from pydantic import BaseModel, EmailStr, Field, field_validator
from urllib.parse import urlsplit

from app.models.enums import TicketStatus


class PublicServiceView(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: str
    prefix: str
    estimated_minutes: int
    estimated_service_minutes: int
    waiting_count: int = 0
    estimated_wait_minutes: int = 0


class PublicBusinessHourView(BaseModel):
    weekday: int
    open_time: time
    close_time: time
    is_closed: bool


class PublicBranchView(BaseModel):
    email_confirmation_available: bool = False
    id: uuid.UUID
    organization_id: uuid.UUID
    name: str
    slug: str
    address: str
    timezone: str
    phone: str | None
    is_open: bool
    today_hours: str | None = None
    active: bool = True
    services: list[PublicServiceView] = []
    business_hours: list[PublicBusinessHourView] = []


class TicketIssueRequest(BaseModel):
    confirmation_email: EmailStr | None = None
    service_id: uuid.UUID
    priority_code: str | None = Field(default=None, max_length=50)


class TicketView(BaseModel):
    id: uuid.UUID
    display_number: str
    status: TicketStatus
    branch_id: uuid.UUID
    branch_name: str
    service_id: uuid.UUID
    service_name: str
    counter_id: uuid.UUID | None
    counter_name: str | None
    business_date: date
    issued_at: datetime
    called_at: datetime | None
    completed_at: datetime | None
    people_ahead: int
    estimated_wait_minutes: int
    current_serving: list[str]
    version: int
    queue_version: int


class TicketIssuedResponse(TicketView):
    access_token: str


class CancelTicketRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class FeedbackRequest(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str | None = Field(default=None, max_length=2000)


class QueueSnapshot(BaseModel):
    branch_id: uuid.UUID
    service_id: uuid.UUID | None = None
    generated_at: datetime
    version: int
    waiting_count: int
    now_serving: list[dict]
    recent_calls: list[dict]


class PublicNotificationView(BaseModel):
    id: uuid.UUID
    kind: str
    payload: dict
    created_at: datetime


class WebPushKeys(BaseModel):
    p256dh: str = Field(min_length=20, max_length=512)
    auth: str = Field(min_length=8, max_length=256)


class WebPushSubscriptionRequest(BaseModel):
    model_config = {"populate_by_name": True}

    endpoint: str = Field(min_length=12, max_length=2048)
    expiration_time: int | None = Field(default=None, alias="expirationTime")
    keys: WebPushKeys

    @field_validator("endpoint")
    @classmethod
    def validate_endpoint(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise ValueError("Web Push endpoint must use HTTPS")
        return value

