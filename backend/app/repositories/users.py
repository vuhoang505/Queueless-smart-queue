from __future__ import annotations

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.identity import User, UserRole


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def by_email(self, email: str) -> User | None:
        statement = (
            select(User)
            .where(func.lower(User.email) == email.strip().lower())
            .options(selectinload(User.role_assignments).selectinload(UserRole.role))
        )
        return await self.session.scalar(statement)

    async def by_id(self, user_id: uuid.UUID) -> User | None:
        statement = (
            select(User)
            .where(User.id == user_id)
            .options(selectinload(User.role_assignments).selectinload(UserRole.role))
        )
        return await self.session.scalar(statement)

