from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.api.deps import get_current_principal
from app.core.database import get_db
from app.core.permissions import Principal
from app.models.queue import Ticket
from app.models.enums import TicketStatus, UserRoleName
from app.models.operations import BranchStreamPosition, StaffSession
from app.models.organization import Branch, Counter
from app.models.queue import TicketEvent
from app.schemas.common import MessageResponse, Page
from app.schemas.staff import (
    CounterStatusRequest,
    ShiftView,
    StaffPerformanceView,
    StaffTicketView,
    StartShiftRequest,
    TicketActionRequest,
    TransferTicketRequest,
)
from app.services.staff_queue import StaffQueueService
from app.services.queue_common import queue_metrics

router = APIRouter(prefix="/staff", tags=["Nhân viên"])


def staff_ticket(
    ticket: Ticket,
    *,
    people_ahead: int = 0,
    estimated_wait_minutes: int | None = None,
    queue_version: int = 0,
) -> StaffTicketView:
    return StaffTicketView(
        id=ticket.id,
        display_number=ticket.display_number,
        status=ticket.status,
        branch_id=ticket.branch_id,
        service_id=ticket.service_id,
        service_name=ticket.service.name,
        counter_id=ticket.counter_id,
        counter_name=ticket.counter.name if ticket.counter else None,
        priority=ticket.priority,
        issued_at=ticket.issued_at,
        called_at=ticket.called_at,
        completed_at=ticket.completed_at,
        version=ticket.version,
        queue_version=queue_version,
        people_ahead=people_ahead,
        estimated_wait_minutes=estimated_wait_minutes,
    )


async def staff_queue_views(
    session: AsyncSession, tickets: list[Ticket]
) -> list[StaffTicketView]:
    views: list[StaffTicketView] = []
    versions: dict[uuid.UUID, int] = {}
    branch_ids = {ticket.branch_id for ticket in tickets}
    if branch_ids:
        rows = await session.execute(
            select(BranchStreamPosition.branch_id, BranchStreamPosition.last_version).where(
                BranchStreamPosition.branch_id.in_(branch_ids)
            )
        )
        versions = {branch_id: version for branch_id, version in rows}
    for ticket in tickets:
        people_ahead, estimated, _ = await queue_metrics(session, ticket)
        views.append(
            staff_ticket(
                ticket,
                people_ahead=people_ahead,
                estimated_wait_minutes=estimated,
                queue_version=versions.get(ticket.branch_id, 0),
            )
        )
    return views


async def staff_ticket_with_stream(
    session: AsyncSession, ticket: Ticket
) -> StaffTicketView:
    position = await session.get(BranchStreamPosition, ticket.branch_id)
    return staff_ticket(ticket, queue_version=position.last_version if position else 0)


def counter_dict(counter: Counter, current_ticket: Ticket | None = None) -> dict:
    status = "open" if counter.status.value == "available" else counter.status.value
    return {
        "id": counter.id,
        "branch_id": counter.branch_id,
        "name": counter.name,
        "code": counter.code,
        "status": status,
        "current_ticket": staff_ticket(current_ticket).model_dump() if current_ticket else None,
        "service_ids": [str(assignment.service_id) for assignment in counter.services],
    }


@router.get("/branches")
async def assigned_branches(
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    principal.require_any_role(
        UserRoleName.STAFF, UserRoleName.BRANCH_MANAGER, UserRoleName.ORGANIZATION_ADMIN
    )
    statement = select(Branch).where(Branch.is_active.is_(True)).order_by(Branch.name)
    if not principal.is_super_admin:
        statement = statement.where(Branch.organization_id == principal.organization_id)
        branch_ids = {grant.branch_id for grant in principal.grants if grant.branch_id}
        organization_wide = any(
            grant.name == UserRoleName.ORGANIZATION_ADMIN and grant.branch_id is None
            for grant in principal.grants
        )
        if not organization_wide:
            statement = statement.where(Branch.id.in_(branch_ids))
    rows = list((await session.scalars(statement)).all())
    return [
        {
            "id": branch.id,
            "organization_id": branch.organization_id,
            "name": branch.name,
            "address": branch.address,
            "timezone": branch.timezone,
            "phone": branch.phone,
            "is_open": branch.is_active,
            "active": branch.is_active,
        }
        for branch in rows
    ]


@router.get("/branches/{branch_id}/counters")
async def branch_counters(
    branch_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[dict]:
    principal.require_branch(branch_id)
    rows = list(
        (
            await session.scalars(
                select(Counter)
                .where(Counter.branch_id == branch_id, Counter.is_active.is_(True))
                .options(selectinload(Counter.services))
                .order_by(Counter.name)
            )
        ).all()
    )
    return [counter_dict(item) for item in rows]


@router.get("/sessions/current")
async def current_session(
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> dict | None:
    shift = await session.scalar(
        select(StaffSession)
        .where(StaffSession.user_id == principal.user_id, StaffSession.ended_at.is_(None))
        .options(joinedload(StaffSession.counter).selectinload(Counter.services))
    )
    if shift is None:
        return None
    principal.require_branch(shift.branch_id)
    current_ticket = await session.scalar(
        select(Ticket)
        .where(
            Ticket.counter_id == shift.counter_id,
            Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]),
        )
        .options(joinedload(Ticket.service), joinedload(Ticket.counter))
        .order_by(Ticket.called_at.desc())
        .limit(1)
    )
    return {
        "id": shift.id,
        "branch_id": shift.branch_id,
        "counter_id": shift.counter_id,
        "started_at": shift.started_at,
        "ended_at": shift.ended_at,
        "counter": counter_dict(shift.counter, current_ticket),
    }


@router.post("/shifts", response_model=ShiftView)
@router.post("/sessions", response_model=ShiftView)
async def start_shift(
    data: StartShiftRequest,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> ShiftView:
    shift = await StaffQueueService(session).start_shift(principal, data.branch_id, data.counter_id)
    return ShiftView(
        id=shift.id,
        branch_id=shift.branch_id,
        counter_id=shift.counter_id,
        started_at=shift.started_at,
        ended_at=shift.ended_at,
        counter=shift.counter,
    )


@router.post("/shifts/current/end", response_model=ShiftView)
async def end_shift(
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> ShiftView:
    shift = await StaffQueueService(session).end_shift(principal)
    return ShiftView(
        id=shift.id,
        branch_id=shift.branch_id,
        counter_id=shift.counter_id,
        started_at=shift.started_at,
        ended_at=shift.ended_at,
        counter=None,
    )


@router.post("/sessions/{session_id}/end", response_model=MessageResponse)
async def end_session_alias(
    session_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    current = await session.scalar(
        select(StaffSession.id).where(
            StaffSession.id == session_id,
            StaffSession.user_id == principal.user_id,
            StaffSession.ended_at.is_(None),
        )
    )
    if current is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("SESSION_NOT_FOUND", "Không tìm thấy ca làm việc")
    await session.rollback()
    await StaffQueueService(session).end_shift(principal)
    return MessageResponse(message="Đã kết thúc ca")


@router.put("/counter/status", response_model=MessageResponse)
async def counter_status(
    data: CounterStatusRequest,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await StaffQueueService(session).set_counter_status(principal, data.status)
    return MessageResponse(message="Đã cập nhật trạng thái quầy")


@router.get("/queue", response_model=list[StaffTicketView])
async def waiting_queue(
    limit: int = Query(default=100, ge=1, le=200),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[StaffTicketView]:
    tickets = await StaffQueueService(session).waiting_queue(principal, limit)
    return await staff_queue_views(session, tickets)


@router.get("/branches/{branch_id}/queue", response_model=list[StaffTicketView])
async def waiting_queue_alias(
    branch_id: uuid.UUID,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> list[StaffTicketView]:
    principal.require_branch(branch_id)
    tickets = await StaffQueueService(session).waiting_queue(principal)
    return await staff_queue_views(session, tickets)


@router.post("/tickets/call-next", response_model=StaffTicketView)
async def call_next(
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    ticket = await StaffQueueService(session).call_next(principal, idempotency_key)
    return await staff_ticket_with_stream(session, ticket)


@router.post("/sessions/{session_id}/next", response_model=StaffTicketView)
async def call_next_alias(
    session_id: uuid.UUID,
    idempotency_key: str = Header(alias="Idempotency-Key", min_length=8, max_length=128),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    active = await session.scalar(
        select(StaffSession.id).where(
            StaffSession.id == session_id,
            StaffSession.user_id == principal.user_id,
            StaffSession.ended_at.is_(None),
        )
    )
    if active is None:
        from app.core.errors import NotFoundError

        raise NotFoundError("SESSION_NOT_FOUND", "Không tìm thấy ca làm việc")
    await session.rollback()
    ticket = await StaffQueueService(session).call_next(principal, idempotency_key)
    return await staff_ticket_with_stream(session, ticket)


@router.post("/tickets/{ticket_id}/recall", response_model=StaffTicketView)
async def recall(
    ticket_id: uuid.UUID,
    data: TicketActionRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    ticket = await StaffQueueService(session).recall(
        principal, ticket_id, data.expected_version if data else None
    )
    return await staff_ticket_with_stream(session, ticket)


@router.post("/tickets/{ticket_id}/start", response_model=StaffTicketView)
async def start_service(
    ticket_id: uuid.UUID,
    data: TicketActionRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    ticket = await StaffQueueService(session).start_service(
        principal, ticket_id, data.expected_version if data else None
    )
    return await staff_ticket_with_stream(session, ticket)


@router.post("/tickets/{ticket_id}/complete", response_model=StaffTicketView)
async def complete(
    ticket_id: uuid.UUID,
    data: TicketActionRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    ticket = await StaffQueueService(session).complete(
        principal, ticket_id, data.expected_version if data else None
    )
    return await staff_ticket_with_stream(session, ticket)


@router.post("/tickets/{ticket_id}/skip", response_model=StaffTicketView)
async def skip(
    ticket_id: uuid.UUID,
    data: TicketActionRequest | None = None,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    ticket = await StaffQueueService(session).skip(
        principal, ticket_id, data.expected_version if data else None
    )
    return await staff_ticket_with_stream(session, ticket)


@router.post("/tickets/{ticket_id}/requeue", response_model=StaffTicketView)
async def requeue(
    ticket_id: uuid.UUID,
    data: TicketActionRequest,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    ticket = await StaffQueueService(session).requeue_skipped(
        principal, ticket_id, data.expected_version
    )
    return await staff_ticket_with_stream(session, ticket)


@router.post("/tickets/{ticket_id}/transfer", response_model=StaffTicketView)
async def transfer(
    ticket_id: uuid.UUID,
    data: TransferTicketRequest,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffTicketView:
    service = StaffQueueService(session)
    ticket = await service.transfer(
        principal,
        ticket_id,
        data.expected_version,
        data.target_service_id,
        data.target_counter_id,
        data.reason,
    )
    return await staff_ticket_with_stream(session, ticket)


@router.get("/performance", response_model=StaffPerformanceView)
async def performance(
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> StaffPerformanceView:
    return StaffPerformanceView(**(await StaffQueueService(session).performance(principal)))


@router.get("/history", response_model=Page[StaffTicketView])
async def history(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> Page[StaffTicketView]:
    base_filter = TicketEvent.actor_user_id == principal.user_id
    total = int(
        await session.scalar(
            select(func.count(func.distinct(TicketEvent.ticket_id))).where(base_filter)
        )
        or 0
    )
    tickets = list(
        (
            await session.scalars(
                select(Ticket)
                .join(TicketEvent, TicketEvent.ticket_id == Ticket.id)
                .where(base_filter)
                .options(joinedload(Ticket.service), joinedload(Ticket.counter))
                .distinct()
                .order_by(Ticket.updated_at.desc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).unique().all()
    )
    return Page(
        items=await staff_queue_views(session, tickets),
        total=total,
        page=page,
        page_size=page_size,
    )

