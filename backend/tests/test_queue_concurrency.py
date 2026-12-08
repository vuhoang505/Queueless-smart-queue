"""PostgreSQL integration scenarios.

These tests intentionally require a dedicated database URL ending in `_test`; they never fall
back to a development or production database.
"""
from __future__ import annotations

import asyncio
import os
import secrets
import uuid
from datetime import UTC, date, datetime, time
from types import SimpleNamespace

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.core.errors import ConflictError, NotFoundError
from app.core.permissions import Principal, RoleGrant
from app.core.security import hash_token, issue_ticket_access_token
from app.models import Base
from app.models.enums import CounterStatus, TicketStatus, UserRoleName
from app.models.identity import User
from app.models.operations import Notification, OutboxEvent, StaffSession
from app.models.organization import Branch, BusinessHour, Counter, CounterService, Organization, Service
from app.models.queue import Ticket, TicketEvent, TicketSequence
from app.services import outbox, public_queue
from app.services.public_queue import PublicQueueService
from app.services.staff_queue import StaffQueueService


@pytest.fixture
async def integration_sessions(monkeypatch):
    url = os.getenv("QUEUELESS_TEST_DATABASE_URL")
    if not url or not url.rsplit("/", 1)[-1].endswith("_test"):
        pytest.skip("Set QUEUELESS_TEST_DATABASE_URL to a dedicated PostgreSQL *_test database")
    monkeypatch.setattr(outbox, "get_redis", lambda: None)
    schema = f"ql_test_{uuid.uuid4().hex}"
    engine = create_async_engine(url, connect_args={"server_settings": {"search_path": schema}})
    try:
        async with engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        yield factory
    finally:
        try:
            async with engine.begin() as connection:
                await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        finally:
            await engine.dispose()


async def _seed_public_queue(factory) -> tuple[uuid.UUID, uuid.UUID]:
    organization_id = uuid.uuid4()
    branch_id = uuid.uuid4()
    service_id = uuid.uuid4()
    counter_id = uuid.uuid4()
    async with factory() as session, session.begin():
        session.add(Organization(id=organization_id, name="Test", slug=f"test-{organization_id.hex[:8]}"))
        await session.flush()
        session.add(
            Branch(
                id=branch_id,
                organization_id=organization_id,
                name="Concurrency",
                slug="concurrency",
                timezone="UTC",
            )
        )
        session.add(
            Service(
                id=service_id,
                organization_id=organization_id,
                code="GENERAL",
                name="General",
                prefix="A",
                estimated_minutes=10,
            )
        )
        await session.flush()
        session.add(
            Counter(
                id=counter_id,
                branch_id=branch_id,
                code="PUBLIC",
                name="Public test counter",
                status=CounterStatus.CLOSED,
            )
        )
        await session.flush()
        session.add(CounterService(counter_id=counter_id, service_id=service_id))
        for weekday in range(7):
            session.add(
                BusinessHour(
                    id=uuid.uuid4(),
                    branch_id=branch_id,
                    weekday=weekday,
                    open_time=time(0, 0),
                    close_time=time(23, 59, 59),
                    is_closed=False,
                )
            )
    return branch_id, service_id


@pytest.mark.integration
@pytest.mark.concurrency
async def test_parallel_ticket_issue_allocates_unique_sequences(integration_sessions) -> None:
    branch_id, service_id = await _seed_public_queue(integration_sessions)

    async def issue(index: int) -> tuple[uuid.UUID, int]:
        async with integration_sessions() as session:
            result = await PublicQueueService(session).issue(
                branch_id=branch_id,
                service_id=service_id,
                idempotency_key=f"parallel-issue-{index:03d}",
                priority_code=None,
            )
            return result.ticket.id, result.ticket.sequence_number

    results = await asyncio.gather(*(issue(index) for index in range(12)))
    assert len({ticket_id for ticket_id, _ in results}) == 12
    assert sorted(sequence for _, sequence in results) == list(range(1, 13))


@pytest.mark.integration
@pytest.mark.concurrency
async def test_parallel_idempotent_issue_returns_one_ticket(integration_sessions) -> None:
    branch_id, service_id = await _seed_public_queue(integration_sessions)

    async def issue() -> tuple[uuid.UUID, str]:
        async with integration_sessions() as session:
            result = await PublicQueueService(session).issue(
                branch_id=branch_id,
                service_id=service_id,
                idempotency_key="same-request-key",
                priority_code=None,
            )
            return result.ticket.id, result.access_token or ""

    results = await asyncio.gather(issue(), issue(), issue())
    assert len({ticket_id for ticket_id, _ in results}) == 1
    assert len({token for _, token in results}) == 1
    assert results[0][1]


@pytest.mark.integration
async def test_ticket_issue_rolls_back_when_notification_cannot_be_saved(
    integration_sessions, monkeypatch
) -> None:
    branch_id, service_id = await _seed_public_queue(integration_sessions)

    async def fail_notification(*args, **kwargs):
        raise RuntimeError("Simulated write failure")

    with monkeypatch.context() as patch:
        patch.setattr(public_queue, "enqueue_notification", fail_notification)
        async with integration_sessions() as session:
            with pytest.raises(RuntimeError, match="Simulated write failure"):
                await PublicQueueService(session).issue(
                    branch_id=branch_id,
                    service_id=service_id,
                    idempotency_key="rollback-issue",
                    priority_code=None,
                )
    async with integration_sessions() as session:
        for model in (Ticket, TicketSequence, TicketEvent, OutboxEvent, Notification):
            assert await session.scalar(select(model.id).limit(1)) is None
    async with integration_sessions() as session:
        issued = await PublicQueueService(session).issue(
            branch_id=branch_id,
            service_id=service_id,
            idempotency_key="rollback-issue",
            priority_code=None,
        )
        assert issued.ticket.sequence_number == 1


@pytest.mark.integration
async def test_cancel_route_rejects_token_for_another_ticket(integration_sessions) -> None:
    from app.api.routes.public import cancel_ticket

    branch_id, service_id = await _seed_public_queue(integration_sessions)
    async with integration_sessions() as session:
        first = await PublicQueueService(session).issue(
            branch_id=branch_id, service_id=service_id,
            idempotency_key="cancel-test-first", priority_code=None,
        )
    async with integration_sessions() as session:
        second = await PublicQueueService(session).issue(
            branch_id=branch_id, service_id=service_id,
            idempotency_key="cancel-test-second", priority_code=None,
        )
    assert second.access_token is not None
    async with integration_sessions() as session:
        with pytest.raises(NotFoundError):
            await cancel_ticket(first.ticket.id, access_token=second.access_token, session=session)
        first_row = await session.get(Ticket, first.ticket.id)
        second_row = await session.get(Ticket, second.ticket.id)
        assert first_row is not None and first_row.status == TicketStatus.WAITING
        assert second_row is not None and second_row.status == TicketStatus.WAITING


@pytest.mark.integration
async def test_confirmation_email_is_queued_once(integration_sessions, monkeypatch) -> None:
    monkeypatch.setattr(
        public_queue, "get_settings",
        lambda: SimpleNamespace(email_confirmation_available=True),
    )
    branch_id, service_id = await _seed_public_queue(integration_sessions)
    request = {
        "branch_id": branch_id,
        "service_id": service_id,
        "idempotency_key": "email-confirmation-retry",
        "priority_code": None,
        "confirmation_email": "customer@example.com",
    }
    async with integration_sessions() as session:
        issued = await PublicQueueService(session).issue(**request)
    async with integration_sessions() as session:
        repeated = await PublicQueueService(session).issue(**request)
        assert repeated.ticket.id == issued.ticket.id
        notifications = list((await session.scalars(
            select(Notification).where(Notification.channel == "email")
        )).all())
        assert len(notifications) == 1
        assert notifications[0].payload["to"] == request["confirmation_email"]
        assert issued.access_token not in notifications[0].payload["text"]
    async with integration_sessions() as session:
        with pytest.raises(ConflictError):
            await PublicQueueService(session).issue(
                **{**request, "confirmation_email": "other@example.com"}
            )


@pytest.mark.integration
async def test_issue_key_cannot_be_reused_for_a_different_service(integration_sessions) -> None:
    branch_id, service_id = await _seed_public_queue(integration_sessions)
    async with integration_sessions() as session:
        await PublicQueueService(session).issue(
            branch_id=branch_id,
            service_id=service_id,
            idempotency_key="same-request-key",
            priority_code=None,
        )
    async with integration_sessions() as session:
        with pytest.raises(ConflictError) as error:
            await PublicQueueService(session).issue(
                branch_id=branch_id,
                service_id=uuid.uuid4(),
                idempotency_key="same-request-key",
                priority_code=None,
            )
    assert error.value.code == "IDEMPOTENCY_KEY_REUSED"


@pytest.mark.integration
@pytest.mark.concurrency
async def test_two_staff_call_next_claim_distinct_tickets(integration_sessions) -> None:
    branch_id, service_id = await _seed_public_queue(integration_sessions)
    organization_id: uuid.UUID
    counter_ids = [uuid.uuid4(), uuid.uuid4()]
    user_ids = [uuid.uuid4(), uuid.uuid4()]
    now = datetime.now(UTC)
    async with integration_sessions() as session:
        branch = await session.get(Branch, branch_id)
        assert branch is not None
        organization_id = branch.organization_id
        await session.rollback()
        async with session.begin():
            for index, (counter_id, user_id) in enumerate(zip(counter_ids, user_ids, strict=True)):
                session.add(
                    Counter(
                        id=counter_id,
                        branch_id=branch_id,
                        code=f"Q{index + 1}",
                        name=f"Counter {index + 1}",
                        status=CounterStatus.AVAILABLE,
                    )
                )
                session.add(CounterService(counter_id=counter_id, service_id=service_id))
                session.add(
                    User(
                        id=user_id,
                        organization_id=organization_id,
                        email=f"staff-{index}@example.test",
                        full_name=f"Staff {index}",
                        password_hash="not-used-by-this-test",
                    )
                )
                session.add(
                    StaffSession(
                        id=uuid.uuid4(),
                        user_id=user_id,
                        branch_id=branch_id,
                        counter_id=counter_id,
                        started_at=now,
                    )
                )
            for sequence in (1, 2):
                ticket_id = uuid.uuid4()
                nonce = secrets.token_bytes(32)
                token = issue_ticket_access_token(ticket_id, nonce)
                session.add(
                    Ticket(
                        id=ticket_id,
                        organization_id=organization_id,
                        branch_id=branch_id,
                        service_id=service_id,
                        display_number=f"A{sequence:03d}",
                        sequence_number=sequence,
                        business_date=date.today(),
                        status=TicketStatus.WAITING,
                        priority=0,
                        version=1,
                        idempotency_key=f"seed-ticket-{sequence}",
                        access_token_hash=hash_token(token),
                        access_token_nonce=nonce,
                        issued_at=now,
                    )
                )

    async def call(index: int) -> uuid.UUID:
        principal = Principal(
            user_id=user_ids[index],
            organization_id=organization_id,
            grants=(RoleGrant(UserRoleName.STAFF, organization_id, branch_id),),
        )
        async with integration_sessions() as session:
            ticket = await StaffQueueService(session).call_next(
                principal, f"parallel-call-{index:03d}"
            )
            return ticket.id

    called = await asyncio.gather(call(0), call(1))
    assert len(set(called)) == 2

    principal = Principal(
        user_id=user_ids[0],
        organization_id=organization_id,
        grants=(RoleGrant(UserRoleName.STAFF, organization_id, branch_id),),
    )
    async with integration_sessions() as session:
        skipped = await StaffQueueService(session).skip(principal, called[0], None)
        skipped_version = skipped.version
    async with integration_sessions() as session:
        await StaffQueueService(session).set_counter_status(principal, CounterStatus.PAUSED)
    async with integration_sessions() as session:
        requeued = await StaffQueueService(session).requeue_skipped(
            principal, called[0], skipped_version
        )
        counter = await session.get(Counter, counter_ids[0])
        assert requeued.status == TicketStatus.WAITING
        assert requeued.counter_id is None
        assert counter is not None and counter.status == CounterStatus.PAUSED

