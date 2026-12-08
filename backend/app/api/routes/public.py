from __future__ import annotations

import hashlib
import uuid

from fastapi import APIRouter, Depends, Header, Query, status
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import rate_limit
from app.models.operations import Notification, PushSubscription
from app.models.organization import Branch, Holiday
from app.core.errors import NotFoundError
from app.core.security import issue_public_ws_ticket, ticket_id_from_access_token
from app.schemas.common import MessageResponse, Page
from app.schemas.public import (
    CancelTicketRequest,
    FeedbackRequest,
    PublicBranchView,
    PublicBusinessHourView,
    PublicNotificationView,
    PublicServiceView,
    QueueSnapshot,
    TicketIssueRequest,
    TicketIssuedResponse,
    TicketView,
    WebPushSubscriptionRequest,
)
from app.repositories.tickets import TicketRepository
from app.services.public_queue import PublicQueueService, TicketPresentation
from app.services.queue_common import branch_now

router = APIRouter(prefix="/public", tags=["Khách hàng"])


def _verify_ticket_path(ticket_id: uuid.UUID, access_token: str) -> None:
    if ticket_id_from_access_token(access_token) != ticket_id:
        raise NotFoundError("TICKET_NOT_FOUND", "Không tìm thấy vé")


async def _opening_today(session: AsyncSession, branch: Branch) -> tuple[bool, str]:
    local = branch_now(branch)
    if not branch.is_active or not branch.accepts_walk_ins:
        return False, "Tạm ngừng nhận vé"
    holiday = await session.scalar(
        select(Holiday).where(
            Holiday.branch_id == branch.id,
            Holiday.holiday_date == local.date(),
        )
    )
    hours = holiday if holiday is not None else next(
        (item for item in branch.business_hours if item.weekday == local.weekday()), None
    )
    if hours is None or hours.is_closed or hours.open_time is None or hours.close_time is None:
        return False, "Đóng cửa hôm nay"
    label = f"{hours.open_time:%H:%M}–{hours.close_time:%H:%M}"
    return hours.open_time <= local.time() < hours.close_time, label


def ticket_response(p: TicketPresentation, *, include_token: bool = False) -> TicketView:
    ticket = p.ticket
    data = {
        "id": ticket.id,
        "display_number": ticket.display_number,
        "status": ticket.status,
        "branch_id": ticket.branch_id,
        "branch_name": ticket.branch.name,
        "service_id": ticket.service_id,
        "service_name": ticket.service.name,
        "counter_id": ticket.counter_id,
        "counter_name": ticket.counter.name if ticket.counter else None,
        "business_date": ticket.business_date,
        "issued_at": ticket.issued_at,
        "called_at": ticket.called_at,
        "completed_at": ticket.completed_at,
        "people_ahead": p.people_ahead,
        "estimated_wait_minutes": p.estimated_wait_minutes,
        "current_serving": p.current_serving,
        "version": ticket.version,
        "queue_version": p.queue_version,
    }
    if include_token:
        return TicketIssuedResponse(**data, access_token=p.access_token or "")
    return TicketView(**data)


@router.get("/branches", response_model=Page[PublicBranchView])
async def list_branches(
    search: str | None = Query(default=None, max_length=100),
    session: AsyncSession = Depends(get_db),
) -> Page[PublicBranchView]:
    branches = await PublicQueueService(session).list_branches(search)
    items: list[PublicBranchView] = []
    for item in branches:
        is_open, today_hours = await _opening_today(session, item)
        items.append(PublicBranchView(
            id=item.id,
            organization_id=item.organization_id,
            name=item.name,
            slug=item.slug,
            address=item.address,
            timezone=item.timezone,
            phone=item.phone,
            is_open=is_open,
            today_hours=today_hours,
            business_hours=[
                PublicBusinessHourView.model_validate(hour, from_attributes=True)
                for hour in item.business_hours
            ],
        ))
    return Page(items=items, total=len(items), page=1, page_size=max(1, len(items)))


@router.get("/branches/{branch_id}", response_model=PublicBranchView)
async def branch_detail(branch_id: uuid.UUID, session: AsyncSession = Depends(get_db)) -> PublicBranchView:
    branch, services, waiting = await PublicQueueService(session).branch_services(branch_id)
    is_open, today_hours = await _opening_today(session, branch)
    return PublicBranchView(
        id=branch.id,
        organization_id=branch.organization_id,
        name=branch.name,
        slug=branch.slug,
        address=branch.address,
        timezone=branch.timezone,
        phone=branch.phone,
        is_open=is_open,
        today_hours=today_hours,
        email_confirmation_available=get_settings().email_confirmation_available,
        services=[
            PublicServiceView(
                id=service.id,
                code=service.code,
                name=service.name,
                description=service.description,
                prefix=service.prefix,
                estimated_minutes=service.estimated_minutes,
                estimated_service_minutes=service.estimated_minutes,
                waiting_count=waiting.get(service.id, 0),
                estimated_wait_minutes=waiting.get(service.id, 0) * service.estimated_minutes,
            )
            for service in services
        ],
        business_hours=[
            PublicBusinessHourView.model_validate(hour, from_attributes=True)
            for hour in branch.business_hours
        ],
    )


@router.get("/branches/{branch_id}/services", response_model=list[PublicServiceView])
async def branch_services(
    branch_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> list[PublicServiceView]:
    _, services, waiting = await PublicQueueService(session).branch_services(branch_id)
    return [
        PublicServiceView(
            id=service.id,
            code=service.code,
            name=service.name,
            description=service.description,
            prefix=service.prefix,
            estimated_minutes=service.estimated_minutes,
            estimated_service_minutes=service.estimated_minutes,
            waiting_count=waiting.get(service.id, 0),
            estimated_wait_minutes=waiting.get(service.id, 0) * service.estimated_minutes,
        )
        for service in services
    ]


@router.post(
    "/branches/{branch_id}/tickets",
    response_model=TicketIssuedResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit)],
)
async def issue_ticket(
    branch_id: uuid.UUID,
    data: TicketIssueRequest,
    idempotency_key: str = Header(alias="Idempotency-Key"),
    session: AsyncSession = Depends(get_db),
) -> TicketIssuedResponse:
    result = await PublicQueueService(session).issue(
        branch_id=branch_id,
        service_id=data.service_id,
        idempotency_key=idempotency_key,
        priority_code=data.priority_code,
        confirmation_email=data.confirmation_email,
    )
    return ticket_response(result, include_token=True)  # type: ignore[return-value]


@router.get("/tickets/{ticket_id}", response_model=TicketView, dependencies=[Depends(rate_limit)])
async def track_ticket(
    ticket_id: uuid.UUID,
    access_token: str = Header(alias="X-Ticket-Access-Token"),
    session: AsyncSession = Depends(get_db),
) -> TicketView:
    _verify_ticket_path(ticket_id, access_token)
    result = await PublicQueueService(session).track(access_token)
    return ticket_response(result)


@router.post("/tickets/{ticket_id}/cancel", response_model=TicketView, dependencies=[Depends(rate_limit)])
async def cancel_ticket(
    ticket_id: uuid.UUID,
    data: CancelTicketRequest | None = None,
    access_token: str = Header(alias="X-Ticket-Access-Token"),
    session: AsyncSession = Depends(get_db),
) -> TicketView:
    _verify_ticket_path(ticket_id, access_token)
    return ticket_response(await PublicQueueService(session).cancel(access_token, data.reason if data else None))


@router.post(
    "/tickets/{ticket_id}/feedback",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit)],
)
async def feedback(
    ticket_id: uuid.UUID,
    data: FeedbackRequest,
    access_token: str = Header(alias="X-Ticket-Access-Token"),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    _verify_ticket_path(ticket_id, access_token)
    await PublicQueueService(session).submit_feedback(access_token, data.rating, data.comment)
    return MessageResponse(message="Cảm ơn bạn đã đánh giá")


@router.get(
    "/tickets/{ticket_id}/notifications",
    response_model=list[PublicNotificationView],
    dependencies=[Depends(rate_limit)],
)
async def ticket_notifications(
    ticket_id: uuid.UUID,
    access_token: str = Header(alias="X-Ticket-Access-Token"),
    session: AsyncSession = Depends(get_db),
) -> list[PublicNotificationView]:
    _verify_ticket_path(ticket_id, access_token)
    tracked = await PublicQueueService(session).track(access_token)
    related_ticket_ids = {ticket_id, tracked.ticket.id}
    rows = list(
        (
            await session.scalars(
                select(Notification)
                .where(
                    Notification.ticket_id.in_(related_ticket_ids),
                    Notification.channel == "in_app",
                )
                .order_by(Notification.created_at.desc())
                .limit(50)
            )
        ).all()
    )
    return [PublicNotificationView.model_validate(row, from_attributes=True) for row in rows]


@router.post(
    "/tickets/{ticket_id}/push-subscriptions",
    response_model=MessageResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit)],
)
async def register_push_subscription(
    ticket_id: uuid.UUID,
    data: WebPushSubscriptionRequest,
    access_token: str = Header(alias="X-Ticket-Access-Token"),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    _verify_ticket_path(ticket_id, access_token)
    endpoint_hash = hashlib.sha256(data.endpoint.encode("utf-8")).hexdigest()
    async with session.begin():
        root_ticket = await TicketRepository(session).public_by_token(
            access_token, for_update=True
        )
        if root_ticket.id != ticket_id:
            raise NotFoundError("TICKET_NOT_FOUND", "Không tìm thấy vé")
        await session.execute(
            pg_insert(PushSubscription)
            .values(
                id=uuid.uuid4(),
                ticket_id=ticket_id,
                endpoint_hash=endpoint_hash,
                subscription=data.model_dump(by_alias=True),
                is_active=True,
            )
            .on_conflict_do_update(
                index_elements=[PushSubscription.ticket_id, PushSubscription.endpoint_hash],
                set_={
                    "subscription": data.model_dump(by_alias=True),
                    "is_active": True,
                    "updated_at": func.now(),
                },
            )
        )
    return MessageResponse(message="Đã bật thông báo đẩy cho vé")


@router.get(
    "/branches/{branch_id}/queue",
    response_model=QueueSnapshot,
    dependencies=[Depends(rate_limit)],
)
async def queue_snapshot(
    branch_id: uuid.UUID,
    service_id: uuid.UUID | None = None,
    session: AsyncSession = Depends(get_db),
) -> QueueSnapshot:
    return QueueSnapshot(**(await PublicQueueService(session).snapshot(branch_id, service_id)))


@router.post(
    "/branches/{branch_id}/ws-ticket",
    dependencies=[Depends(rate_limit)],
)
async def websocket_ticket(
    branch_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    await PublicQueueService(session).snapshot(branch_id)
    return {"ticket": issue_public_ws_ticket(branch_id)}

