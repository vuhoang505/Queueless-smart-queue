from __future__ import annotations

import asyncio
import os
import uuid

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.enums import UserRoleName
from app.models.identity import Role, User, UserRole


async def create_super_admin() -> None:
    if os.getenv("QUEUELESS_BOOTSTRAP_CONFIRM") != "CREATE_SUPER_ADMIN":
        raise RuntimeError("Set QUEUELESS_BOOTSTRAP_CONFIRM=CREATE_SUPER_ADMIN explicitly")
    raw_email = os.getenv("QUEUELESS_BOOTSTRAP_ADMIN_EMAIL", "").strip().lower()
    password = os.getenv("QUEUELESS_BOOTSTRAP_ADMIN_PASSWORD", "")
    full_name = os.getenv("QUEUELESS_BOOTSTRAP_ADMIN_NAME", "Super Admin").strip()
    try:
        email = str(TypeAdapter(EmailStr).validate_python(raw_email))
    except ValidationError as exc:
        raise RuntimeError("QUEUELESS_BOOTSTRAP_ADMIN_EMAIL is invalid") from exc
    if len(password) < 16:
        raise RuntimeError("QUEUELESS_BOOTSTRAP_ADMIN_PASSWORD must contain at least 16 characters")
    if len(full_name) < 2:
        raise RuntimeError("QUEUELESS_BOOTSTRAP_ADMIN_NAME is invalid")

    async with SessionLocal() as session, session.begin():
        if await session.scalar(select(User.id).where(User.email == email)) is not None:
            raise RuntimeError("An account with this email already exists; no changes were made")
        roles: dict[UserRoleName, Role] = {}
        for role_name in UserRoleName:
            role = await session.scalar(select(Role).where(Role.name == role_name))
            if role is None:
                role = Role(
                    id=uuid.uuid4(),
                    name=role_name,
                    description=role_name.value,
                    is_system=True,
                )
                session.add(role)
            roles[role_name] = role
        user = User(
            id=uuid.uuid4(),
            organization_id=None,
            email=email,
            full_name=full_name,
            password_hash=hash_password(password),
        )
        session.add(user)
        session.add(
            UserRole(
                id=uuid.uuid4(),
                user_id=user.id,
                role_id=roles[UserRoleName.SUPER_ADMIN].id,
                organization_id=None,
                branch_id=None,
            )
        )
    print(f"Created Super Admin account: {email}")


if __name__ == "__main__":
    asyncio.run(create_super_admin())
