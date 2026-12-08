from __future__ import annotations

import secrets
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.errors import ConflictError, NotFoundError
from app.core.permissions import Principal
from app.core.security import hash_token, issue_ticket_access_token
from app.models.enums import CounterStatus, TicketStatus, UserRoleName
from app.models.operations import PushSubscription, StaffSession
from app.models.organization import Branch, Counter, CounterService, Service
from app.models.queue import Ticket, TicketEvent
from app.repositories.tickets import TicketRepository
from app.services.audit import append_audit_log
from app.services.notifications import enqueue_notification
from app.services.outbox import append_outbox_event, publish_outbox_event_best_effort
from app.services.queue_common import allocate_sequence, append_ticket_event, business_date_for
from app.services.state_machine import ensure_transition


class StaffQueueService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.tickets = TicketRepository(session)

    async def start_shift(
        self, principal: Principal, branch_id: uuid.UUID, counter_id: uuid.UUID
    ) -> StaffSession:
        principal.require_any_role(
            UserRoleName.STAFF, UserRoleName.BRANCH_MANAGER, UserRoleName.ORGANIZATION_ADMIN
        )
        principal.require_branch(branch_id)
        event_id: uuid.UUID
        now = datetime.now(UTC)
        async with self.session.begin():
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
                {"lock_key": f"start-shift:{principal.user_id}"},
            )
            counter = await self.session.scalar(
                select(Counter)
                .where(
                    Counter.id == counter_id,
                    Counter.branch_id == branch_id,
                    Counter.is_active.is_(True),
                )
                .with_for_update()
            )
            if counter is None:
                raise NotFoundError("COUNTER_NOT_FOUND", "Không tìm thấy quầy")
            active = await self.session.scalar(
                select(StaffSession).where(
                    StaffSession.ended_at.is_(None),
                    or_(
                        StaffSession.user_id == principal.user_id,
                        StaffSession.counter_id == counter_id,
                    ),
                )
            )
            if active is not None:
                raise ConflictError("SHIFT_ALREADY_ACTIVE", "Nhân viên hoặc quầy đã có ca đang hoạt động")
            shift = StaffSession(
                id=uuid.uuid4(),
                user_id=principal.user_id,
                branch_id=branch_id,
                counter_id=counter_id,
                started_at=now,
            )
            shift.counter = counter
            self.session.add(shift)
            counter.status = CounterStatus.AVAILABLE
            counter.accepts_new_tickets = True
            outbox = await append_outbox_event(
                self.session,
                aggregate_type="counter",
                aggregate_id=counter.id,
                branch_id=branch_id,
                event_type="counter.status_changed",
                event_version=1,
                payload={"counter_id": str(counter.id), "status": counter.status.value},
            )
            event_id = outbox.id
            append_audit_log(
                self.session,
                action="staff.shift_started",
                resource_type="staff_session",
                resource_id=shift.id,
                actor_user_id=principal.user_id,
                organization_id=principal.organization_id,
                branch_id=branch_id,
                details={"counter_id": str(counter_id)},
            )
        await publish_outbox_event_best_effort(event_id)
        return shift

    async def end_shift(self, principal: Principal) -> StaffSession:
        event_id: uuid.UUID
        now = datetime.now(UTC)
        async with self.session.begin():
            shift = await self._active_shift(principal.user_id, for_update=True)
            principal.require_branch(shift.branch_id)
            active_ticket = await self.session.scalar(
                select(Ticket.id).where(
                    Ticket.counter_id == shift.counter_id,
                    Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]),
                )
            )
            if active_ticket is not None:
                raise ConflictError(
                    "COUNTER_HAS_ACTIVE_TICKET", "Cần hoàn tất hoặc chuyển vé hiện tại trước khi kết thúc ca"
                )
            counter = await self.session.get(Counter, shift.counter_id, with_for_update=True)
            assert counter is not None
            shift.ended_at = now
            counter.status = CounterStatus.CLOSED
            counter.accepts_new_tickets = False
            outbox = await append_outbox_event(
                self.session,
                aggregate_type="counter",
                aggregate_id=counter.id,
                branch_id=shift.branch_id,
                event_type="counter.status_changed",
                event_version=1,
                payload={"counter_id": str(counter.id), "status": counter.status.value},
            )
            event_id = outbox.id
            append_audit_log(
                self.session,
                action="staff.shift_ended",
                resource_type="staff_session",
                resource_id=shift.id,
                actor_user_id=principal.user_id,
                organization_id=principal.organization_id,
                branch_id=shift.branch_id,
            )
        await publish_outbox_event_best_effort(event_id)
        return shift

    async def set_counter_status(
        self, principal: Principal, status: CounterStatus
    ) -> Counter:
        if status not in {CounterStatus.AVAILABLE, CounterStatus.PAUSED}:
            raise ConflictError("INVALID_COUNTER_STATUS", "Chỉ có thể tiếp tục hoặc tạm dừng nhận khách")
        event_id: uuid.UUID
        async with self.session.begin():
            shift = await self._active_shift(principal.user_id, for_update=True)
            principal.require_branch(shift.branch_id)
            counter = await self.session.get(Counter, shift.counter_id, with_for_update=True)
            assert counter is not None
            active = await self.session.scalar(
                select(Ticket.id).where(
                    Ticket.counter_id == counter.id,
                    Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]),
                )
            )
            if active is not None:
                raise ConflictError("COUNTER_BUSY", "Quầy đang phục vụ nên không thể đổi trạng thái")
            counter.status = status
            counter.accepts_new_tickets = status == CounterStatus.AVAILABLE
            outbox = await append_outbox_event(
                self.session,
                aggregate_type="counter",
                aggregate_id=counter.id,
                branch_id=shift.branch_id,
                event_type="counter.status_changed",
                event_version=1,
                payload={"counter_id": str(counter.id), "status": status.value},
            )
            event_id = outbox.id
            append_audit_log(
                self.session,
                action="counter.status_changed",
                resource_type="counter",
                resource_id=counter.id,
                actor_user_id=principal.user_id,
                organization_id=principal.organization_id,
                branch_id=shift.branch_id,
                details={"status": status.value},
            )
        await publish_outbox_event_best_effort(event_id)
        return counter

    async def call_next(self, principal: Principal, idempotency_key: str) -> Ticket:
        event_id: uuid.UUID
        now = datetime.now(UTC)
        async with self.session.begin():
            shift = await self._active_shift(principal.user_id, for_update=True)
            principal.require_branch(shift.branch_id)
            await self.session.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
                {"lock_key": f"call-next:{principal.user_id}:{idempotency_key}"},
            )
            existing = await self.session.scalar(
                select(Ticket)
                .join(TicketEvent, TicketEvent.ticket_id == Ticket.id)
                .where(
                    TicketEvent.actor_user_id == principal.user_id,
                    TicketEvent.event_type == "ticket.called",
                    TicketEvent.data["idempotency_key"].astext == idempotency_key,
                    TicketEvent.data["shift_id"].astext == str(shift.id),
                )
                .options(joinedload(Ticket.service), joinedload(Ticket.counter))
                .order_by(TicketEvent.created_at.desc())
                .limit(1)
            )
            if existing is not None:
                return existing
            counter = await self.session.get(Counter, shift.counter_id, with_for_update=True)
            if counter is None or not counter.is_active or counter.status != CounterStatus.AVAILABLE:
                raise ConflictError("COUNTER_NOT_AVAILABLE", "Quầy chưa sẵn sàng gọi số")
            current = await self.session.scalar(
                select(Ticket.id).where(
                    Ticket.counter_id == counter.id,
                    Ticket.status.in_([TicketStatus.CALLING, TicketStatus.SERVING]),
                )
            )
            if current is not None:
                raise ConflictError("COUNTER_HAS_ACTIVE_TICKET", "Quầy đang có vé chưa xử lý xong")
            service_ids = list(
                (
                    await self.session.scalars(
                        select(CounterService.service_id).where(CounterService.counter_id == counter.id)
                    )
                ).all()
            )
            if not service_ids:
                raise ConflictError("COUNTER_HAS_NO_SERVICES", "Quầy chưa được gán dịch vụ")
            ticket = await self.session.scalar(
                select(Ticket)
                .where(
                    Ticket.branch_id == shift.branch_id,
                    Ticket.service_id.in_(service_ids),
                    Ticket.status == TicketStatus.WAITING,
                    or_(Ticket.expires_at.is_(None), Ticket.expires_at > now),
                    or_(Ticket.preferred_counter_id.is_(None), Ticket.preferred_counter_id == counter.id),
                )
                .order_by(Ticket.priority.desc(), Ticket.issued_at.asc(), Ticket.id.asc())
                .with_for_update(skip_locked=True)
                .limit(1)
            )
            if ticket is None:
                raise NotFoundError("QUEUE_EMPTY", "Hiện không có khách đang chờ")
            previous = ticket.status
            ticket.status = TicketStatus.CALLING
            ticket.counter_id = counter.id
            ticket.called_at = now
            ticket.version += 1
            counter.status = CounterStatus.BUSY
            outbox = await append_ticket_event(
                self.session,
                ticket=ticket,
                event_type="ticket.called",
                from_status=previous,
                actor_user_id=principal.user_id,
                data={"idempotency_key": idempotency_key, "shift_id": str(shift.id)},
            )
            await enqueue_notification(
                self.session,
                channel="in_app",
                kind="ticket_called",
                dedupe_key=f"ticket:{ticket.id}:{ticket.version}:called:in_app",
                ticket_id=ticket.id,
                payload={
                    "title": "Đã đến lượt",
                    "message": f"Vui lòng đến quầy {counter.name}.",
                    "ticket_id": str(ticket.id),
                    "display_number": ticket.display_number,
                    "counter_name": counter.name,
                    "status": ticket.status.value,
                },
            )
            push_subscriptions = await self._push_subscriptions_for(ticket)
            for subscription in push_subscriptions:
                await enqueue_notification(
                    self.session,
                    channel="web_push",
                    kind="ticket_called",
                    dedupe_key=(
                        f"ticket:{ticket.id}:{ticket.version}:called:push:{subscription.id}"
                    ),
                    ticket_id=ticket.id,
                    payload={
                        "subscription": subscription.subscription,
                        "notification": {
                            "title": f"Đã đến lượt {ticket.display_number}",
                            "body": f"Vui lòng đến quầy {counter.name}.",
                            "url": f"/ve/{subscription.ticket_id}",
                            "tag": f"ticket-{subscription.ticket_id}",
                        },
                    },
                )
            branch = await self.session.get(Branch, shift.branch_id)
            if branch is not None and branch.notification_enabled:
                near_turn = list(
                    (
                        await self.session.scalars(
                            select(Ticket)
                            .where(
                                Ticket.branch_id == shift.branch_id,
                                Ticket.service_id == ticket.service_id,
                                Ticket.status == TicketStatus.WAITING,
                            )
                            .order_by(
                                Ticket.priority.desc(),
                                Ticket.issued_at.asc(),
                                Ticket.id.asc(),
                            )
                            .limit(branch.near_turn_threshold)
                        )
                    ).all()
                )
                for waiting_ticket in near_turn:
                    await enqueue_notification(
                        self.session,
                        channel="in_app",
                        kind="ticket_near_turn",
                        dedupe_key=f"ticket:{waiting_ticket.id}:near_turn:in_app",
                        ticket_id=waiting_ticket.id,
                        payload={
                            "title": "Sắp đến lượt",
                            "message": (
                                f"Vé {waiting_ticket.display_number} sắp được gọi; "
                                "vui lòng chuẩn bị đến quầy."
                            ),
                            "ticket_id": str(waiting_ticket.id),
                            "display_number": waiting_ticket.display_number,
                            "status": TicketStatus.WAITING.value,
                        },
                    )
                    waiting_subscriptions = await self._push_subscriptions_for(waiting_ticket)
                    for subscription in waiting_subscriptions:
                        await enqueue_notification(
                            self.session,
                            channel="web_push",
                            kind="ticket_near_turn",
                            dedupe_key=(
                                f"ticket:{waiting_ticket.id}:near_turn:push:{subscription.id}"
                            ),
                            ticket_id=waiting_ticket.id,
                            payload={
                                "subscription": subscription.subscription,
                                "notification": {
                                    "title": f"Sắp đến lượt {waiting_ticket.display_number}",
                                    "body": "Vui lòng chuẩn bị đến quầy phục vụ.",
                                    "url": f"/ve/{subscription.ticket_id}",
                                    "tag": f"ticket-{subscription.ticket_id}",
                                },
                            },
                        )
            event_id = outbox.id
            append_audit_log(
                self.session,
                action="ticket.called",
                resource_type="ticket",
                resource_id=ticket.id,
                actor_user_id=principal.user_id,
                organization_id=principal.organization_id,
                branch_id=ticket.branch_id,
                details={"counter_id": str(counter.id)},
            )
        await publish_outbox_event_best_effort(event_id)
        return await self._load_staff_ticket(ticket.id)

    async def recall(
        self, principal: Principal, ticket_id: uuid.UUID, expected_version: int | None
    ) -> Ticket:
        return await self._transition(
            principal,
            ticket_id,
            expected_version,
            target=TicketStatus.CALLING,
            event_type="ticket.recalled",
            allow_same=True,
        )

    async def start_service(
        self, principal: Principal, ticket_id: uuid.UUID, expected_version: int | None
    ) -> Ticket:
        return await self._transition(
            principal,
            ticket_id,
            expected_version,
            target=TicketStatus.SERVING,
            event_type="ticket.started",
        )

    async def complete(
        self, principal: Principal, ticket_id: uuid.UUID, expected_version: int | None
    ) -> Ticket:
        return await self._transition(
            principal,
            ticket_id,
            expected_version,
            target=TicketStatus.COMPLETED,
            event_type="ticket.completed",
        )

    async def skip(
        self, principal: Principal, ticket_id: uuid.UUID, expected_version: int | None
    ) -> Ticket:
        return await self._transition(
            principal,
            ticket_id,
            expected_version,
            target=TicketStatus.SKIPPED,
            event_type="ticket.skipped",
        )

    async def requeue_skipped(
        self, principal: Principal, ticket_id: uuid.UUID, expected_version: int | None
    ) -> Ticket:
        return await self._transition(
            principal,
            ticket_id,
            expected_version,
            target=TicketStatus.WAITING,
            event_type="ticket.requeued",
        )

    async def transfer(
        self,
        principal: Principal,
        ticket_id: uuid.UUID,
        expected_version: int | None,
        target_service_id: uuid.UUID,
        target_counter_id: uuid.UUID | None,
        reason: str,
    ) -> Ticket:
        outbox_ids: list[uuid.UUID] = []
        now = datetime.now(UTC)
        async with self.session.begin():
            shift = await self._active_shift(principal.user_id, for_update=True)
            source = await self.tickets.by_id_for_update(ticket_id)
            self._verify_owned_ticket(principal, shift, source, expected_version)
            ensure_transition(source.status, TicketStatus.TRANSFERRED)
            target_service = await self.session.scalar(
                select(Service).where(
                    Service.id == target_service_id,
                    Service.organization_id == source.organization_id,
                    Service.is_active.is_(True),
                )
            )
            if target_service is None:
                raise NotFoundError("SERVICE_NOT_FOUND", "Không tìm thấy dịch vụ đích")
            supported_at_branch = await self.session.scalar(
                select(CounterService.counter_id)
                .join(Counter, Counter.id == CounterService.counter_id)
                .where(
                    CounterService.service_id == target_service.id,
                    Counter.branch_id == source.branch_id,
                    Counter.is_active.is_(True),
                )
                .limit(1)
            )
            if supported_at_branch is None:
                raise ConflictError(
                    "SERVICE_NOT_AVAILABLE_AT_BRANCH",
                    "Dịch vụ đích chưa được cấu hình tại chi nhánh này",
                )
            if target_counter_id is not None:
                target_counter = await self.session.scalar(
                    select(Counter)
                    .join(CounterService, CounterService.counter_id == Counter.id)
                    .where(
                        Counter.id == target_counter_id,
                        Counter.branch_id == source.branch_id,
                        CounterService.service_id == target_service.id,
                        Counter.is_active.is_(True),
                    )
                )
                if target_counter is None:
                    raise ConflictError("INVALID_TARGET_COUNTER", "Quầy đích không phục vụ dịch vụ này")
            branch = await self.session.get(Branch, source.branch_id)
            assert branch is not None
            business_date = business_date_for(branch)
            number = await allocate_sequence(
                self.session,
                branch_id=source.branch_id,
                service_id=target_service.id,
                business_date=business_date,
            )
            previous = source.status
            source.status = TicketStatus.TRANSFERRED
            source.version += 1
            source_event = await append_ticket_event(
                self.session,
                ticket=source,
                event_type="ticket.transferred",
                from_status=previous,
                actor_user_id=principal.user_id,
                data={
                    "target_service_id": str(target_service_id),
                    "target_counter_id": str(target_counter_id) if target_counter_id else None,
                    "reason": reason,
                },
            )
            outbox_ids.append(source_event.id)

            new_id = uuid.uuid4()
            nonce = secrets.token_bytes(32)
            token = issue_ticket_access_token(new_id, nonce)
            replacement = Ticket(
                id=new_id,
                organization_id=source.organization_id,
                branch_id=source.branch_id,
                service_id=target_service.id,
                preferred_counter_id=target_counter_id,
                parent_ticket_id=source.id,
                display_number=f"{target_service.prefix}{number:03d}",
                sequence_number=number,
                business_date=business_date,
                status=TicketStatus.WAITING,
                priority=source.priority,
                version=1,
                idempotency_key=f"transfer:{source.id}:{source.version}",
                access_token_hash=hash_token(token),
                access_token_nonce=nonce,
                issued_at=now,
                expires_at=source.expires_at,
            )
            self.session.add(replacement)
            replacement_event = await append_ticket_event(
                self.session,
                ticket=replacement,
                event_type="ticket.issued",
                from_status=None,
                actor_user_id=principal.user_id,
                data={"transferred_from": str(source.id)},
            )
            await enqueue_notification(
                self.session,
                channel="in_app",
                kind="ticket_transferred",
                dedupe_key=f"ticket:{replacement.id}:{replacement.version}:transferred:in_app",
                ticket_id=replacement.id,
                payload={
                    "title": "Vé đã được chuyển",
                    "message": f"Số mới của bạn là {replacement.display_number}.",
                    "ticket_id": str(replacement.id),
                    "previous_ticket_id": str(source.id),
                    "display_number": replacement.display_number,
                    "status": replacement.status.value,
                },
            )
            outbox_ids.append(replacement_event.id)

            counter = await self.session.get(Counter, shift.counter_id, with_for_update=True)
            if counter is not None:
                counter.status = CounterStatus.AVAILABLE
            append_audit_log(
                self.session,
                action="ticket.transferred",
                resource_type="ticket",
                resource_id=source.id,
                actor_user_id=principal.user_id,
                organization_id=principal.organization_id,
                branch_id=source.branch_id,
                details={"replacement_ticket_id": str(replacement.id), "reason": reason},
            )
        for event_id in outbox_ids:
            await publish_outbox_event_best_effort(event_id)
        return await self._load_staff_ticket(replacement.id)

    async def waiting_queue(self, principal: Principal, limit: int = 100) -> list[Ticket]:
        shift = await self._active_shift(principal.user_id)
        principal.require_branch(shift.branch_id)
        service_ids = select(CounterService.service_id).where(
            CounterService.counter_id == shift.counter_id
        )
        return list(
            (
                await self.session.scalars(
                    select(Ticket)
                    .where(
                        Ticket.branch_id == shift.branch_id,
                        Ticket.service_id.in_(service_ids),
                        Ticket.status.in_([TicketStatus.WAITING, TicketStatus.SKIPPED]),
                        or_(Ticket.expires_at.is_(None), Ticket.expires_at > datetime.now(UTC)),
                        or_(
                            Ticket.status == TicketStatus.WAITING,
                            Ticket.counter_id == shift.counter_id,
                        ),
                        or_(
                            Ticket.preferred_counter_id.is_(None),
                            Ticket.preferred_counter_id == shift.counter_id,
                        ),
                    )
                    .options(joinedload(Ticket.service), joinedload(Ticket.counter))
                    .order_by(Ticket.priority.desc(), Ticket.issued_at.asc(), Ticket.id.asc())
                    .limit(limit)
                )
            ).all()
        )

    async def performance(self, principal: Principal) -> dict[str, int | float]:
        shift = await self._active_shift(principal.user_id)
        principal.require_branch(shift.branch_id)
        completed, skipped = (
            await self.session.execute(
                select(
                    func.count(TicketEvent.id).filter(
                        TicketEvent.event_type == "ticket.completed"
                    ),
                    func.count(TicketEvent.id).filter(
                        TicketEvent.event_type == "ticket.skipped"
                    ),
                ).where(
                    TicketEvent.actor_user_id == principal.user_id,
                    TicketEvent.created_at >= shift.started_at,
                )
            )
        ).one()
        avg_seconds = await self.session.scalar(
            select(
                func.avg(func.extract("epoch", Ticket.completed_at - Ticket.service_started_at))
            ).where(
                Ticket.counter_id == shift.counter_id,
                Ticket.completed_at >= shift.started_at,
                Ticket.status == TicketStatus.COMPLETED,
            )
        )
        active_minutes = (datetime.now(UTC) - shift.started_at).total_seconds() / 60
        return {
            "completed_count": int(completed or 0),
            "skipped_count": int(skipped or 0),
            "average_service_minutes": round(float(avg_seconds or 0) / 60, 2),
            "active_minutes": round(active_minutes, 2),
        }

    async def _transition(
        self,
        principal: Principal,
        ticket_id: uuid.UUID,
        expected_version: int | None,
        *,
        target: TicketStatus,
        event_type: str,
        allow_same: bool = False,
    ) -> Ticket:
        event_id: uuid.UUID
        now = datetime.now(UTC)
        async with self.session.begin():
            shift = await self._active_shift(principal.user_id, for_update=True)
            ticket = await self.tickets.by_id_for_update(ticket_id)
            self._verify_owned_ticket(principal, shift, ticket, expected_version)
            if not (allow_same and ticket.status == target):
                ensure_transition(ticket.status, target)
            previous = ticket.status
            if target == TicketStatus.WAITING:
                if ticket.expires_at is not None and ticket.expires_at <= now:
                    raise ConflictError("TICKET_EXPIRED", "Vé đã hết hạn")
                ticket.counter_id = None
                ticket.called_at = None
            ticket.status = target
            ticket.version += 1
            if target == TicketStatus.SERVING:
                ticket.service_started_at = now
            elif target == TicketStatus.COMPLETED:
                ticket.completed_at = now
            if target != TicketStatus.WAITING:
                counter = await self.session.get(Counter, shift.counter_id, with_for_update=True)
                assert counter is not None
                if target in {TicketStatus.COMPLETED, TicketStatus.SKIPPED}:
                    counter.status = CounterStatus.AVAILABLE
                else:
                    counter.status = CounterStatus.BUSY
            outbox = await append_ticket_event(
                self.session,
                ticket=ticket,
                event_type=event_type,
                from_status=previous,
                actor_user_id=principal.user_id,
            )
            notification_kind = event_type.removeprefix("ticket.").replace(".", "_")
            await enqueue_notification(
                self.session,
                channel="in_app",
                kind=f"ticket_{notification_kind}",
                dedupe_key=(
                    f"ticket:{ticket.id}:{ticket.version}:{notification_kind}:in_app"
                ),
                ticket_id=ticket.id,
                payload={
                    "title": "Trạng thái vé đã thay đổi",
                    "message": f"Vé {ticket.display_number}: {target.value}.",
                    "ticket_id": str(ticket.id),
                    "display_number": ticket.display_number,
                    "status": target.value,
                },
            )
            event_id = outbox.id
            append_audit_log(
                self.session,
                action=event_type,
                resource_type="ticket",
                resource_id=ticket.id,
                actor_user_id=principal.user_id,
                organization_id=principal.organization_id,
                branch_id=ticket.branch_id,
                details={"from": previous.value, "to": target.value},
            )
        await publish_outbox_event_best_effort(event_id)
        return await self._load_staff_ticket(ticket.id)

    async def _active_shift(self, user_id: uuid.UUID, *, for_update: bool = False) -> StaffSession:
        statement = select(StaffSession).where(
            StaffSession.user_id == user_id,
            StaffSession.ended_at.is_(None),
        )
        if for_update:
            statement = statement.with_for_update()
        shift = await self.session.scalar(statement)
        if shift is None:
            raise ConflictError("NO_ACTIVE_SHIFT", "Bạn chưa bắt đầu ca làm việc")
        return shift

    @staticmethod
    def _verify_owned_ticket(
        principal: Principal,
        shift: StaffSession,
        ticket: Ticket,
        expected_version: int | None,
    ) -> None:
        principal.require_branch(ticket.branch_id)
        if ticket.branch_id != shift.branch_id or ticket.counter_id != shift.counter_id:
            raise ConflictError("TICKET_NOT_AT_COUNTER", "Vé không thuộc quầy hiện tại")
        if expected_version is not None and ticket.version != expected_version:
            raise ConflictError(
                "TICKET_VERSION_CONFLICT",
                "Vé đã được cập nhật bởi thao tác khác; vui lòng tải lại",
            )

    async def _load_staff_ticket(self, ticket_id: uuid.UUID) -> Ticket:
        ticket = await self.session.scalar(
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .options(joinedload(Ticket.service), joinedload(Ticket.counter))
            .execution_options(populate_existing=True)
        )
        assert ticket is not None
        return ticket

    async def _push_subscriptions_for(self, ticket: Ticket) -> list[PushSubscription]:
        related_ids = {ticket.id}
        parent_id = ticket.parent_ticket_id
        for _ in range(20):
            if parent_id is None or parent_id in related_ids:
                break
            related_ids.add(parent_id)
            parent_id = await self.session.scalar(
                select(Ticket.parent_ticket_id).where(Ticket.id == parent_id)
            )
        return list(
            (
                await self.session.scalars(
                    select(PushSubscription).where(
                        PushSubscription.ticket_id.in_(related_ids),
                        PushSubscription.is_active.is_(True),
                    )
                )
            ).all()
        )

