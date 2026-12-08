from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import DomainError
from app.models.enums import CounterStatus, TicketStatus
from app.models.operations import OutboxEvent
from app.models.organization import Branch, BusinessHour, Counter, CounterService, Holiday
from app.models.queue import Ticket, TicketEvent, TicketSequence
from app.services.outbox import append_outbox_event


def branch_now(branch: Branch, now: datetime | None = None) -> datetime:
    current = now or datetime.now(UTC)
    try:
        return current.astimezone(ZoneInfo(branch.timezone))
    except ZoneInfoNotFoundError as exc:
        raise DomainError("INVALID_BRANCH_TIMEZONE", "Múi giờ chi nhánh không hợp lệ", 500) from exc


def business_date_for(branch: Branch, now: datetime | None = None) -> date:
    local = branch_now(branch, now)
    if local.timetz().replace(tzinfo=None) < branch.queue_day_rollover:
        return (local - timedelta(days=1)).date()
    return local.date()


async def ensure_branch_is_open(
    session: AsyncSession, branch: Branch, now: datetime | None = None
) -> datetime:
    local = branch_now(branch, now)
    holiday = await session.scalar(
        select(Holiday).where(
            Holiday.branch_id == branch.id,
            Holiday.holiday_date == local.date(),
        )
    )
    if holiday is not None:
        if holiday.is_closed:
            raise DomainError("BRANCH_CLOSED", "Chi nhánh nghỉ hôm nay", 409)
        is_in_range = (
            holiday.open_time is not None
            and holiday.close_time is not None
            and holiday.open_time <= local.time() < holiday.close_time
        )
        if not is_in_range:
            raise DomainError("OUTSIDE_BUSINESS_HOURS", "Ngoài giờ lấy số", 409)
        assert holiday.close_time is not None
        return datetime.combine(
            local.date(), holiday.close_time, tzinfo=local.tzinfo
        ).astimezone(UTC)

    hours = await session.scalar(
        select(BusinessHour).where(
            BusinessHour.branch_id == branch.id,
            BusinessHour.weekday == local.weekday(),
        )
    )
    if hours is None or hours.is_closed:
        raise DomainError("BRANCH_CLOSED", "Chi nhánh hiện không làm việc", 409)
    if not (hours.open_time <= local.time() < hours.close_time):
        raise DomainError("OUTSIDE_BUSINESS_HOURS", "Ngoài giờ lấy số", 409)
    return datetime.combine(
        local.date(), hours.close_time, tzinfo=local.tzinfo
    ).astimezone(UTC)


async def allocate_sequence(
    session: AsyncSession,
    *,
    branch_id: uuid.UUID,
    service_id: uuid.UUID,
    business_date: date,
) -> int:
    await session.execute(
        pg_insert(TicketSequence)
        .values(
            branch_id=branch_id,
            service_id=service_id,
            business_date=business_date,
            last_value=0,
        )
        .on_conflict_do_nothing(
            index_elements=[
                TicketSequence.branch_id,
                TicketSequence.service_id,
                TicketSequence.business_date,
            ]
        )
    )
    sequence = await session.scalar(
        select(TicketSequence)
        .where(
            TicketSequence.branch_id == branch_id,
            TicketSequence.service_id == service_id,
            TicketSequence.business_date == business_date,
        )
        .with_for_update()
    )
    if sequence is None:
        raise DomainError("SEQUENCE_ALLOCATION_FAILED", "Không thể cấp số lúc này", 503)
    sequence.last_value += 1
    return sequence.last_value


async def append_ticket_event(
    session: AsyncSession,
    *,
    ticket: Ticket,
    event_type: str,
    from_status: TicketStatus | None,
    actor_user_id: uuid.UUID | None,
    data: dict | None = None,
) -> OutboxEvent:
    now = datetime.now(UTC)
    event = TicketEvent(
        ticket_id=ticket.id,
        branch_id=ticket.branch_id,
        actor_user_id=actor_user_id,
        event_type=event_type,
        from_status=from_status,
        to_status=ticket.status,
        version=ticket.version,
        data=data or {},
        created_at=now,
    )
    session.add(event)
    payload = {
        "ticket_id": str(ticket.id),
        "display_number": ticket.display_number,
        "status": ticket.status.value,
        "service_id": str(ticket.service_id),
        "counter_id": str(ticket.counter_id) if ticket.counter_id else None,
        "ticket_version": ticket.version,
    }
    return await append_outbox_event(
        session,
        aggregate_type="ticket",
        aggregate_id=ticket.id,
        branch_id=ticket.branch_id,
        event_type=event_type,
        event_version=ticket.version,
        payload=payload,
    )


async def queue_metrics(
    session: AsyncSession, ticket: Ticket
) -> tuple[int, int, list[str]]:
    people_ahead = 0
    if ticket.status in {TicketStatus.WAITING, TicketStatus.SKIPPED}:
        people_ahead = int(
            await session.scalar(
                select(func.count(Ticket.id)).where(
                    Ticket.branch_id == ticket.branch_id,
                    Ticket.service_id == ticket.service_id,
                    Ticket.business_date == ticket.business_date,
                    Ticket.status == TicketStatus.WAITING,
                        or_(Ticket.expires_at.is_(None), Ticket.expires_at > datetime.now(UTC)),
                    or_(
                        Ticket.priority > ticket.priority,
                        and_(
                            Ticket.priority == ticket.priority,
                            or_(
                                Ticket.issued_at < ticket.issued_at,
                                and_(
                                    Ticket.issued_at == ticket.issued_at,
                                    Ticket.id < ticket.id,
                                ),
                            ),
                        ),
                    ),
                )
            )
            or 0
        )

    active_counters = int(
        await session.scalar(
            select(func.count())
            .select_from(CounterService)
            .join(
                Counter,
                Counter.id == CounterService.counter_id,
            )
            .where(
                CounterService.service_id == ticket.service_id,
                Counter.branch_id == ticket.branch_id,
                Counter.is_active.is_(True),
                Counter.status.in_([CounterStatus.AVAILABLE, CounterStatus.BUSY]),
            )
        )
        or 0
    )
    active_counters = max(1, active_counters)
    estimated = (people_ahead * ticket.service.estimated_minutes + active_counters - 1) // active_counters
    serving = list(
        (
            await session.scalars(
                select(Ticket.display_number)
                .where(
                    Ticket.branch_id == ticket.branch_id,
                    Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]),
                )
                .order_by(Ticket.called_at.desc())
                .limit(10)
            )
        ).all()
    )
    return people_ahead, estimated, serving


async def daily_ticket_counts(
    session: AsyncSession,
    *,
    branch_id: uuid.UUID,
    service_id: uuid.UUID,
    business_date: date,
) -> tuple[int, int]:
    row = (
        await session.execute(
            select(
                func.count(Ticket.id),
                func.count(Ticket.id).filter(Ticket.service_id == service_id),
            ).where(Ticket.branch_id == branch_id, Ticket.business_date == business_date)
        )
    ).one()
    return int(row[0]), int(row[1])


async def waiting_counts_by_service(
    session: AsyncSession, branch_id: uuid.UUID
) -> dict[uuid.UUID, int]:
    rows = await session.execute(
        select(Ticket.service_id, func.count(Ticket.id))
        .where(Ticket.branch_id == branch_id, Ticket.status == TicketStatus.WAITING)
        .group_by(Ticket.service_id)
    )
    return {service_id: int(count) for service_id, count in rows}

