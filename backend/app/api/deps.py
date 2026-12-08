from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import Depends
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.database import get_db
from app.core.errors import DomainError
from app.core.permissions import Principal, RoleGrant
from app.core.security import decode_auth_token
from app.models.identity import RefreshSession, User, UserRole
from app.models.enums import UserRoleName
from app.models.organization import Branch, Organization

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def principal_from_token(
    session: AsyncSession, token: str, *, close_read_transaction: bool = False
) -> Principal:
    payload = decode_auth_token(token, "access")
    try:
        user_id = uuid.UUID(payload["sub"])
        session_id = uuid.UUID(payload["sid"])
    except (KeyError, ValueError) as exc:
        raise DomainError("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ", 401) from exc
    refresh_session = await session.scalar(
        select(RefreshSession.id).where(
            RefreshSession.id == session_id,
            RefreshSession.user_id == user_id,
            RefreshSession.revoked_at.is_(None),
            RefreshSession.expires_at > datetime.now(UTC),
        )
    )
    if refresh_session is None:
        raise DomainError("SESSION_REVOKED", "Phiên đăng nhập đã bị thu hồi", 401)
    user = await session.scalar(
        select(User)
        .where(User.id == user_id, User.is_active.is_(True))
        .options(selectinload(User.role_assignments).selectinload(UserRole.role))
    )
    if user is None:
        raise DomainError("ACCOUNT_DISABLED", "Tài khoản không hoạt động", 401)
    if user.organization_id is not None:
        organization_active = await session.scalar(
            select(Organization.is_active).where(Organization.id == user.organization_id)
        )
        if organization_active is not True:
            raise DomainError(
                "ORGANIZATION_DISABLED",
                "Tổ chức của tài khoản hiện không hoạt động",
                401,
            )
    grants = tuple(
        RoleGrant(
            name=assignment.role.name,
            organization_id=assignment.organization_id,
            branch_id=assignment.branch_id,
        )
        for assignment in user.role_assignments
    )
    allowed_branch_ids = {
        grant.branch_id for grant in grants if grant.branch_id is not None
    }
    organization_wide = any(
        grant.name == UserRoleName.ORGANIZATION_ADMIN
        and grant.organization_id == user.organization_id
        and grant.branch_id is None
        for grant in grants
    )
    if organization_wide and user.organization_id is not None:
        allowed_branch_ids.update(
            (await session.scalars(select(Branch.id).where(Branch.organization_id == user.organization_id))).all()
        )
    principal = Principal(
        user_id=user.id,
        organization_id=user.organization_id,
        grants=grants,
        allowed_branch_ids=frozenset(allowed_branch_ids),
    )
    if close_read_transaction:
        await session.rollback()
    return principal


async def get_current_principal(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_db),
) -> Principal:
    return await principal_from_token(session, token, close_read_transaction=True)

