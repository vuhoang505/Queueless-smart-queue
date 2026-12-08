from __future__ import annotations

import asyncio
import os
import uuid
from datetime import time

from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.enums import UserRoleName
from app.models.identity import Role, User, UserRole
from app.models.organization import Branch, BusinessHour, Counter, CounterService, Organization, Service


async def seed() -> None:
    settings = get_settings()
    if settings.environment == "production":
        raise RuntimeError("Seed data is disabled in production")
    password = os.getenv("QUEUELESS_SEED_ADMIN_PASSWORD")
    if not password or len(password) < 12 or password.startswith("CHANGE_ME"):
        raise RuntimeError("Set QUEUELESS_SEED_ADMIN_PASSWORD (minimum 12 characters)")
    async with SessionLocal() as session, session.begin():
        if await session.scalar(select(Organization.id).where(Organization.slug == "demo")):
            return
        organization = Organization(id=uuid.uuid4(), name="QueueLess Demo", slug="demo")
        branch = Branch(
            id=uuid.uuid4(),
            organization_id=organization.id,
            name="Chi nhánh Trung tâm",
            slug="trung-tam",
            address="Dữ liệu demo – chỉ dùng cho môi trường phát triển",
        )
        service = Service(
            id=uuid.uuid4(),
            organization_id=organization.id,
            code="GENERAL",
            name="Tư vấn chung",
            prefix="A",
            estimated_minutes=10,
        )
        counter = Counter(id=uuid.uuid4(), branch_id=branch.id, code="Q01", name="Quầy 01")
        session.add(organization)
        await session.flush()
        session.add_all([branch, service])
        await session.flush()
        session.add(counter)
        await session.flush()
        session.add(CounterService(counter_id=counter.id, service_id=service.id))
        for weekday in range(7):
            session.add(
                BusinessHour(
                    id=uuid.uuid4(),
                    branch_id=branch.id,
                    weekday=weekday,
                    open_time=time(8),
                    close_time=time(17),
                    is_closed=weekday >= 5,
                )
            )
        roles = {}
        for role_name in UserRoleName:
            role = await session.scalar(select(Role).where(Role.name == role_name))
            if role is None:
                role = Role(id=uuid.uuid4(), name=role_name, description=role_name.value)
                session.add(role)
            roles[role_name] = role
        admin = User(
            id=uuid.uuid4(),
            organization_id=organization.id,
            email="admin@example.com",
            full_name="Quản trị Demo",
            password_hash=hash_password(password),
        )
        session.add(admin)
        session.add(
            UserRole(
                id=uuid.uuid4(),
                user_id=admin.id,
                role_id=roles[UserRoleName.ORGANIZATION_ADMIN].id,
                organization_id=organization.id,
            )
        )


if __name__ == "__main__":
    asyncio.run(seed())

