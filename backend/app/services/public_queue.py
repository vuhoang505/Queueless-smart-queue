from __future__ import annotations

import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from app.core.config import get_settings
from app.core.errors import ConflictError, DomainError, NotFoundError
from app.core.security import hash_token, issue_ticket_access_token
from app.models.enums import TicketStatus
from app.models.operations import BranchStreamPosition, Feedback, Notification
from app.models.organization import Branch, Counter, CounterService, Organization, Service
from app.models.queue import Ticket
from app.repositories.tickets import TicketRepository
from app.services.notifications import enqueue_notification
from app.services.outbox import publish_outbox_event_best_effort
from app.services.queue_common import (
    allocate_sequence,
    append_ticket_event,
    business_date_for,
    daily_ticket_counts,
    ensure_branch_is_open,
    queue_metrics,
    waiting_counts_by_service,
)
from app.services.state_machine import ensure_transition


@dataclass(slots=True)
class TicketPresentation:
    ticket: Ticket
    people_ahead: int
    estimated_wait_minutes: int
    current_serving: list[str]
    access_token: str | None = None
    queue_version: int = 0


class PublicQueueService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tickets = TicketRepository(session)

    async def list_branches(self, search: str | None = None) -> list[Branch]:
        statement = (
            select(Branch)
            .join(Organization, Organization.id == Branch.organization_id)
            .where(Branch.is_active.is_(True), Organization.is_active.is_(True))
            .options(selectinload(Branch.business_hours))
            .order_by(Branch.name)
        )
        if search:
            pattern = f"%{search.strip()}%"
            statement = statement.where(Branch.name.ilike(pattern) | Branch.address.ilike(pattern))
        return list((await self.session.scalars(statement)).unique().all())

    async def branch_services(self, branch_id: uuid.UUID) -> tuple[Branch, list[Service], dict[uuid.UUID, int]]:
        branch = await self.session.scalar(
            select(Branch)
            .join(Organization, Organization.id == Branch.organization_id)
            .where(
                Branch.id == branch_id,
                Branch.is_active.is_(True),
                Organization.is_active.is_(True),
            )
            .options(selectinload(Branch.business_hours))
        )
        if branch is None:
            raise NotFoundError("BRANCH_NOT_FOUND", "Không tìm thấy chi nhánh")
        services = list(
            (
                await self.session.scalars(
                    select(Service)
                    .join(CounterService, CounterService.service_id == Service.id)
                    .join(Counter, Counter.id == CounterService.counter_id)
                    .where(
                        Service.organization_id == branch.organization_id,
                        Service.is_active.is_(True),
                        Counter.branch_id == branch.id,
                        Counter.is_active.is_(True),
                    )
                    .distinct()
                    .order_by(Service.name)
                )
            ).all()
        )
        return branch, services, await waiting_counts_by_service(self.session, branch.id)

    async def issue(
        self,
        *,
        branch_id: uuid.UUID,
        service_id: uuid.UUID,
        idempotency_key: str,
        priority_code: str | None,
        confirmation_email: str | None = None,
    ) -> TicketPresentation:
        if not 8 <= len(idempotency_key) <= 128 or idempotency_key.startswith("transfer:"):
            raise DomainError(
                "INVALID_IDEMPOTENCY_KEY",
                "Idempotency-Key không hợp lệ",
                422,
            )
        if priority_code:
            raise DomainError(
                "PRIORITY_REQUIRES_VERIFICATION",
                "Vui lòng xác minh đối tượng ưu tiên tại quầy hỗ trợ",
                422,
            )

        event_id: uuid.UUID | None = None
        access_token: str
        async with self.session.begin():
            # Transaction-scoped advisory lock serializes retries before a ticket row exists.
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
                {"lock_key": f"issue:{branch_id}:{idempotency_key}"},
            )
            existing = await self.session.scalar(
                select(Ticket)
                .where(
                    Ticket.branch_id == branch_id,
                    Ticket.idempotency_key == idempotency_key,
                )
                .options(
                    joinedload(Ticket.branch),
                    joinedload(Ticket.service),
                    joinedload(Ticket.counter),
                )
            )
            if existing is not None:
                if existing.parent_ticket_id is not None or existing.service_id != service_id:
                    raise ConflictError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "Idempotency-Key đã được dùng cho một yêu cầu cấp số khác",
                    )
                previous_email = await self.session.scalar(
                    select(Notification.payload["to"].astext).where(
                        Notification.dedupe_key == f"ticket:{existing.id}:email-confirmation"
                    )
                )
                if previous_email != confirmation_email:
                    raise ConflictError(
                        "IDEMPOTENCY_KEY_REUSED",
                        "Giữ nguyên địa chỉ email khi thử lại yêu cầu cấp số",
                    )
                ticket = existing
                access_token = issue_ticket_access_token(ticket.id, ticket.access_token_nonce)
            else:
                settings = get_settings()
                if confirmation_email and not settings.email_confirmation_available:
                    raise DomainError(
                        "EMAIL_CONFIRMATION_UNAVAILABLE",
                        "Hiện không thể gửi email xác nhận. Bạn có thể lấy số mà không nhập email.",
                        422,
                    )
                branch = await self.session.scalar(
                    select(Branch)
                    .join(Organization, Organization.id == Branch.organization_id)
                    .where(
                        Branch.id == branch_id,
                        Branch.is_active.is_(True),
                        Organization.is_active.is_(True),
                    )
                    .with_for_update(of=Branch, key_share=True)
                )
                if branch is None or not branch.accepts_walk_ins:
                    raise NotFoundError("BRANCH_NOT_AVAILABLE", "Chi nhánh hiện không nhận lấy số")
                service = await self.session.scalar(
                    select(Service)
                    .join(CounterService, CounterService.service_id == Service.id)
                    .join(Counter, Counter.id == CounterService.counter_id)
                    .where(
                        Service.id == service_id,
                        Service.organization_id == branch.organization_id,
                        Service.is_active.is_(True),
                        Counter.branch_id == branch.id,
                        Counter.is_active.is_(True),
                    )
                    .limit(1)
                )
                if service is None:
                    raise NotFoundError("SERVICE_NOT_FOUND", "Dịch vụ không tồn tại tại chi nhánh")
                expires_at = await ensure_branch_is_open(self.session, branch)
                business_date = business_date_for(branch)
                branch_count, service_count = await daily_ticket_counts(
                    self.session,
                    branch_id=branch.id,
                    service_id=service.id,
                    business_date=business_date,
                )
                if branch.max_daily_tickets is not None and branch_count >= branch.max_daily_tickets:
                    raise ConflictError("BRANCH_DAILY_LIMIT", "Chi nhánh đã đạt giới hạn vé hôm nay")
                if service.daily_limit is not None and service_count >= service.daily_limit:
                    raise ConflictError("SERVICE_DAILY_LIMIT", "Dịch vụ đã đạt giới hạn vé hôm nay")

                sequence_number = await allocate_sequence(
                    self.session,
                    branch_id=branch.id,
                    service_id=service.id,
                    business_date=business_date,
                )
                ticket_id = uuid.uuid4()
                nonce = secrets.token_bytes(32)
                access_token = issue_ticket_access_token(ticket_id, nonce)
                now = datetime.now(UTC)
                ticket = Ticket(
                    id=ticket_id,
                    organization_id=branch.organization_id,
                    branch_id=branch.id,
                    service_id=service.id,
                    display_number=f"{service.prefix}{sequence_number:03d}",
                    sequence_number=sequence_number,
                    business_date=business_date,
                    status=TicketStatus.WAITING,
                    priority=service.default_priority if branch.priority_enabled else 0,
                    version=1,
                    idempotency_key=idempotency_key,
                    access_token_hash=hash_token(access_token),
                    access_token_nonce=nonce,
                    issued_at=now,
                    expires_at=expires_at,
                )
                ticket.branch = branch
                ticket.service = service
                self.session.add(ticket)
                outbox = await append_ticket_event(
                    self.session,
                    ticket=ticket,
                    event_type="ticket.issued",
                    from_status=None,
                    actor_user_id=None,
                )
                await enqueue_notification(
                    self.session,
                    channel="in_app",
                    kind="ticket_issued",
                    dedupe_key=f"ticket:{ticket.id}:{ticket.version}:issued:in_app",
                    ticket_id=ticket.id,
                    payload={
                        "title": "Đã cấp số",
                        "message": f"Số của bạn là {ticket.display_number}.",
                        "ticket_id": str(ticket.id),
                        "display_number": ticket.display_number,
                        "status": ticket.status.value,
                    },
                )
                if confirmation_email:
                    await enqueue_notification(
                        self.session,
                        channel="email",
                        kind="ticket_confirmation",
                        dedupe_key=f"ticket:{ticket.id}:email-confirmation",
                        ticket_id=ticket.id,
                        payload={
                            "to": confirmation_email,
                            "subject": "Xác nhận lấy số QueueLess",
                            "text": (
                                f"Số của bạn là {ticket.display_number}.\n"
                                "Mở Vé của tôi trên trình duyệt đã lấy số để theo dõi lượt."
                            ),
                        },
                    )
                event_id = outbox.id

        if event_id is not None:
            await publish_outbox_event_best_effort(event_id)
        people_ahead, estimated, current = await queue_metrics(self.session, ticket)
        queue_version = await self._queue_version(ticket.branch_id)
        return TicketPresentation(
            ticket,
            people_ahead,
            estimated,
            current,
            access_token=access_token,
            queue_version=queue_version,
        )

    async def track(self, access_token: str) -> TicketPresentation:
        root = await self.tickets.public_by_token(access_token)
        ticket = await self._latest_descendant(root)
        people_ahead, estimated, current = await queue_metrics(self.session, ticket)
        return TicketPresentation(
            ticket,
            people_ahead,
            estimated,
            current,
            queue_version=await self._queue_version(ticket.branch_id),
        )

    async def cancel(self, access_token: str, reason: str | None) -> TicketPresentation:
        event_id: uuid.UUID
        async with self.session.begin():
            root = await self.tickets.public_by_token(access_token, for_update=True)
            ticket = await self._latest_descendant(root, for_update=True)
            if ticket.status != TicketStatus.WAITING:
                raise ConflictError(
                    "TICKET_CANCELLATION_CLOSED",
                    "Chỉ có thể hủy vé khi vé còn đang chờ",
                )
            if not ticket.service.allow_cancellation:
                raise ConflictError("CANCELLATION_DISABLED", "Dịch vụ này không cho phép hủy vé")
            cutoff = ticket.branch.cancellation_cutoff_minutes
            if cutoff > 0:
                _, estimated_wait, _ = await queue_metrics(self.session, ticket)
                if estimated_wait <= cutoff:
                    raise ConflictError(
                        "CANCELLATION_CUTOFF_REACHED",
                        "Vé đã quá gần lượt phục vụ nên không thể hủy trực tuyến",
                    )
            ensure_transition(ticket.status, TicketStatus.CANCELLED)
            previous = ticket.status
            ticket.status = TicketStatus.CANCELLED
            ticket.cancelled_at = datetime.now(UTC)
            ticket.version += 1
            outbox = await append_ticket_event(
                self.session,
                ticket=ticket,
                event_type="ticket.cancelled",
                from_status=previous,
                actor_user_id=None,
                data={"reason": reason} if reason else {},
            )
            await enqueue_notification(
                self.session,
                channel="in_app",
                kind="ticket_cancelled",
                dedupe_key=f"ticket:{ticket.id}:{ticket.version}:cancelled:in_app",
                ticket_id=ticket.id,
                payload={
                    "title": "Vé đã hủy",
                    "message": f"Vé {ticket.display_number} đã được hủy.",
                    "ticket_id": str(ticket.id),
                    "display_number": ticket.display_number,
                    "status": ticket.status.value,
                },
            )
            event_id = outbox.id
        await publish_outbox_event_best_effort(event_id)
        people_ahead, estimated, current = await queue_metrics(self.session, ticket)
        return TicketPresentation(
            ticket,
            people_ahead,
            estimated,
            current,
            queue_version=await self._queue_version(ticket.branch_id),
        )

    async def submit_feedback(self, access_token: str, rating: int, comment: str | None) -> Feedback:
        async with self.session.begin():
            root = await self.tickets.public_by_token(access_token, for_update=True)
            ticket = await self._latest_descendant(root, for_update=True)
            if ticket.status != TicketStatus.COMPLETED:
                raise ConflictError("TICKET_NOT_COMPLETED", "Chỉ có thể đánh giá vé đã hoàn thành")
            existing = await self.session.scalar(select(Feedback).where(Feedback.ticket_id == ticket.id))
            if existing is not None:
                raise ConflictError("FEEDBACK_ALREADY_EXISTS", "Vé này đã được đánh giá")
            feedback = Feedback(id=uuid.uuid4(), ticket_id=ticket.id, rating=rating, comment=comment)
            self.session.add(feedback)
        return feedback

    async def snapshot(self, branch_id: uuid.UUID, service_id: uuid.UUID | None = None) -> dict:
        branch_exists = await self.session.scalar(
            select(Branch.id)
            .join(Organization, Organization.id == Branch.organization_id)
            .where(
                Branch.id == branch_id,
                Branch.is_active.is_(True),
                Organization.is_active.is_(True),
            )
        )
        if branch_exists is None:
            raise NotFoundError("BRANCH_NOT_FOUND", "Không tìm thấy chi nhánh")
        # Read the cursor first so commits during snapshot assembly can still be replayed.
        version = await self._queue_version(branch_id)
        filters = [Ticket.branch_id == branch_id]
        if service_id is not None:
            filters.append(Ticket.service_id == service_id)
        waiting_count = int(
            await self.session.scalar(
                select(func.count(Ticket.id)).where(*filters, Ticket.status == TicketStatus.WAITING)
            )
            or 0
        )
        current_rows = list(
            (
                await self.session.scalars(
                    select(Ticket)
                    .where(*filters, Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]))
                    .options(joinedload(Ticket.branch), joinedload(Ticket.service), joinedload(Ticket.counter))
                    .order_by(Ticket.called_at.desc())
                    .limit(20)
                )
            ).all()
        )
        recent_rows = list(
            (
                await self.session.scalars(
                    select(Ticket)
                    .where(*filters, Ticket.called_at.is_not(None))
                    .options(joinedload(Ticket.branch), joinedload(Ticket.service), joinedload(Ticket.counter))
                    .order_by(Ticket.called_at.desc())
                    .limit(10)
                )
            ).all()
        )
        def public_row(ticket: Ticket) -> dict:
            return {
                "id": str(ticket.id),
                "display_number": ticket.display_number,
                "status": ticket.status.value,
                "branch_id": str(ticket.branch_id),
                "branch_name": ticket.branch.name,
                "service_id": str(ticket.service_id),
                "service_name": ticket.service.name,
                "counter_id": str(ticket.counter_id) if ticket.counter_id else None,
                "counter_name": ticket.counter.name if ticket.counter else None,
                "people_ahead": 0,
                "estimated_wait_minutes": 0,
                "issued_at": ticket.issued_at.isoformat(),
                "called_at": ticket.called_at.isoformat() if ticket.called_at else None,
                "completed_at": ticket.completed_at.isoformat() if ticket.completed_at else None,
                "version": ticket.version,
                "queue_version": version,
            }
        return {
            "branch_id": branch_id,
            "service_id": service_id,
            "generated_at": datetime.now(UTC),
            "version": version,
            "waiting_count": waiting_count,
            "now_serving": [public_row(ticket) for ticket in current_rows],
            "recent_calls": [public_row(ticket) for ticket in recent_rows],
        }

    async def _queue_version(self, branch_id: uuid.UUID) -> int:
        position = await self.session.get(BranchStreamPosition, branch_id)
        return position.last_version if position else 0

    async def _latest_descendant(self, root: Ticket, *, for_update: bool = False) -> Ticket:
        current = root
        for _ in range(20):
            statement = (
                select(Ticket)
                .where(Ticket.parent_ticket_id == current.id)
                .options(
                    joinedload(Ticket.branch),
                    joinedload(Ticket.service),
                    joinedload(Ticket.counter),
                )
                .order_by(Ticket.created_at.desc())
                .limit(1)
            )
            if for_update:
                statement = statement.with_for_update(of=Ticket)
            child = await self.session.scalar(statement)
            if child is None:
                return current
            current = child
        raise DomainError("TRANSFER_CHAIN_TOO_DEEP", "Lịch sử chuyển vé không hợp lệ", 500)

