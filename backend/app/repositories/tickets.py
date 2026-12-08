from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.core.errors import DomainError, NotFoundError
from app.core.security import ticket_id_from_access_token, verify_ticket_access_token
from app.models.queue import Ticket


class TicketRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def public_by_token(self, access_token: str, *, for_update: bool = False) -> Ticket:
        ticket_id = ticket_id_from_access_token(access_token)
        statement = (
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .options(
                joinedload(Ticket.branch),
                joinedload(Ticket.service),
                joinedload(Ticket.counter),
            )
        )
        if for_update:
            statement = statement.with_for_update(of=Ticket)
        ticket = await self.session.scalar(statement)
        if ticket is None:
            raise NotFoundError("TICKET_NOT_FOUND", "Không tìm thấy vé")
        if not verify_ticket_access_token(
            access_token, ticket.id, ticket.access_token_nonce, ticket.access_token_hash
        ):
            raise DomainError("INVALID_TICKET_TOKEN", "Mã truy cập vé không hợp lệ", 401)
        return ticket

    async def by_id_for_update(self, ticket_id: uuid.UUID) -> Ticket:
        statement = (
            select(Ticket)
            .where(Ticket.id == ticket_id)
            .options(joinedload(Ticket.service), joinedload(Ticket.counter))
            .with_for_update(of=Ticket)
        )
        ticket = await self.session.scalar(statement)
        if ticket is None:
            raise NotFoundError("TICKET_NOT_FOUND", "Không tìm thấy vé")
        return ticket

