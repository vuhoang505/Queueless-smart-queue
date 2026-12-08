from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import AliasChoices, BaseModel, Field

from app.models.enums import CounterStatus, TicketStatus


class StartShiftRequest(BaseModel):
    branch_id: uuid.UUID
    counter_id: uuid.UUID


class CounterBrief(BaseModel):
    model_config = {"from_attributes": True}

    id: uuid.UUID
    branch_id: uuid.UUID
    name: str
    code: str
    status: CounterStatus


class ShiftView(BaseModel):
    id: uuid.UUID
    branch_id: uuid.UUID
    counter_id: uuid.UUID
    started_at: datetime
    ended_at: datetime | None
    counter: CounterBrief | None = None


class CounterStatusRequest(BaseModel):
    status: CounterStatus


class TicketActionRequest(BaseModel):
    expected_version: int | None = Field(default=None, ge=1)


class TransferTicketRequest(TicketActionRequest):
    target_service_id: uuid.UUID = Field(
        validation_alias=AliasChoices("target_service_id", "service_id")
    )
    target_counter_id: uuid.UUID | None = Field(
        default=None, validation_alias=AliasChoices("target_counter_id", "counter_id")
    )
    reason: str = Field(default="Chuyển theo yêu cầu nghiệp vụ", min_length=2, max_length=500)


class StaffTicketView(BaseModel):
    id: uuid.UUID
    display_number: str
    status: TicketStatus
    branch_id: uuid.UUID
    service_id: uuid.UUID
    service_name: str
    counter_id: uuid.UUID | None
    counter_name: str | None = None
    priority: int
    issued_at: datetime
    called_at: datetime | None
    completed_at: datetime | None = None
    version: int
    queue_version: int
    people_ahead: int = 0
    estimated_wait_minutes: int | None = None


class StaffPerformanceView(BaseModel):
    completed_count: int
    skipped_count: int
    average_service_minutes: float
    active_minutes: float

