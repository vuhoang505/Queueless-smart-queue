from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import DomainError
from app.core.security import (
    decode_auth_token,
    encode_auth_token,
    hash_password,
    hash_token,
    password_needs_rehash,
    verify_password,
)
from app.models.identity import RefreshSession, User
from app.models.organization import Organization
from app.repositories.users import UserRepository
from app.services.audit import append_audit_log


@dataclass(frozen=True, slots=True)
class AuthPair:
    access_token: str
    refresh_token: str
    expires_in: int


class AuthService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.users = UserRepository(session)
        self.settings = get_settings()

    async def _organization_active(self, user: User) -> bool:
        if user.organization_id is None:
            return True
        return await self.session.scalar(
            select(Organization.is_active).where(Organization.id == user.organization_id)
        ) is True

    async def login(
        self, email: str, password: str, *, ip_address: str | None, user_agent: str | None
    ) -> AuthPair:
        now = datetime.now(UTC)
        async with self.session.begin():
            user = await self.users.by_email(email)
            if user is None or not user.is_active or not verify_password(password, user.password_hash):
                raise DomainError("INVALID_CREDENTIALS", "Email hoặc mật khẩu không đúng", 401)
            if not await self._organization_active(user):
                raise DomainError("ORGANIZATION_DISABLED", "Tổ chức hiện không hoạt động", 401)
            if password_needs_rehash(user.password_hash):
                user.password_hash = hash_password(password)
            user.last_login_at = now
            pair = self._new_session(user, family_id=uuid.uuid4(), now=now, ip_address=ip_address, user_agent=user_agent)
            append_audit_log(
                self.session,
                action="auth.login",
                resource_type="user",
                resource_id=user.id,
                actor_user_id=user.id,
                organization_id=user.organization_id,
                ip_address=ip_address,
                user_agent=user_agent,
            )
        return pair

    async def rotate(
        self, refresh_token: str, *, ip_address: str | None, user_agent: str | None
    ) -> AuthPair:
        payload = decode_auth_token(refresh_token, "refresh")
        try:
            session_id = uuid.UUID(payload["sid"])
            user_id = uuid.UUID(payload["sub"])
        except (KeyError, ValueError) as exc:
            raise DomainError("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ", 401) from exc

        now = datetime.now(UTC)
        failure: DomainError | None = None
        pair: AuthPair | None = None
        async with self.session.begin():
            current = await self.session.scalar(
                select(RefreshSession)
                .where(RefreshSession.id == session_id)
                .with_for_update()
            )
            if current is None or current.user_id != user_id:
                raise DomainError("INVALID_REFRESH_SESSION", "Phiên làm mới không tồn tại", 401)
            if current.revoked_at is not None:
                await self.session.execute(
                    update(RefreshSession)
                    .where(
                        RefreshSession.family_id == current.family_id,
                        RefreshSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=now)
                )
                failure = DomainError(
                    "REFRESH_TOKEN_REUSE",
                    "Phát hiện token đã sử dụng lại; toàn bộ phiên liên quan đã bị thu hồi",
                    401,
                )
            elif current.expires_at <= now or current.token_hash != hash_token(refresh_token):
                current.revoked_at = now
                failure = DomainError("REFRESH_TOKEN_EXPIRED", "Phiên đăng nhập đã hết hạn", 401)
            else:
                user = await self.users.by_id(user_id)
                if user is None or not user.is_active:
                    current.revoked_at = now
                    failure = DomainError("ACCOUNT_DISABLED", "Tài khoản đã bị vô hiệu hóa", 401)
                elif not await self._organization_active(user):
                    current.revoked_at = now
                    failure = DomainError("ORGANIZATION_DISABLED", "Tổ chức hiện không hoạt động", 401)
                else:
                    current.revoked_at = now
                    pair, replacement = self._build_pair_and_model(
                        user,
                        family_id=current.family_id,
                        now=now,
                        ip_address=ip_address,
                        user_agent=user_agent,
                    )
                    self.session.add(replacement)
                    current.replaced_by_id = replacement.id
        if failure is not None:
            raise failure
        assert pair is not None
        return pair

    async def logout(self, refresh_token: str) -> None:
        payload = decode_auth_token(refresh_token, "refresh")
        try:
            session_id = uuid.UUID(payload["sid"])
        except (KeyError, ValueError) as exc:
            raise DomainError("INVALID_TOKEN", "Phiên đăng nhập không hợp lệ", 401) from exc
        async with self.session.begin():
            current = await self.session.scalar(
                select(RefreshSession)
                .where(RefreshSession.id == session_id)
                .with_for_update()
            )
            if current is not None and current.revoked_at is None:
                current.revoked_at = datetime.now(UTC)

    def _new_session(
        self,
        user: User,
        *,
        family_id: uuid.UUID,
        now: datetime,
        ip_address: str | None,
        user_agent: str | None,
    ) -> AuthPair:
        pair, model = self._build_pair_and_model(
            user,
            family_id=family_id,
            now=now,
            ip_address=ip_address,
            user_agent=user_agent,
        )
        self.session.add(model)
        return pair

    def _build_pair_and_model(
        self,
        user: User,
        *,
        family_id: uuid.UUID,
        now: datetime,
        ip_address: str | None,
        user_agent: str | None,
    ) -> tuple[AuthPair, RefreshSession]:
        model = RefreshSession(
            id=uuid.uuid4(),
            user_id=user.id,
            family_id=family_id,
            token_hash="pending",
            expires_at=now + timedelta(days=self.settings.refresh_token_days),
            ip_address=ip_address,
            user_agent=user_agent,
        )
        access = encode_auth_token(
            subject=user.id,
            token_type="access",
            expires_delta=timedelta(minutes=self.settings.access_token_minutes),
            session_id=model.id,
        )
        refresh = encode_auth_token(
            subject=user.id,
            token_type="refresh",
            expires_delta=timedelta(days=self.settings.refresh_token_days),
            session_id=model.id,
        )
        model.token_hash = hash_token(refresh)
        return (
            AuthPair(
                access_token=access,
                refresh_token=refresh,
                expires_in=self.settings.access_token_minutes * 60,
            ),
            model,
        )

    async def change_password(
        self,
        user_id: uuid.UUID,
        organization_id: uuid.UUID | None,
        current_password: str,
        new_password: str,
    ) -> None:
        now = datetime.now(UTC)
        async with self.session.begin():
            locked = await self.session.get(User, user_id, with_for_update=True)
            if locked is None:
                raise DomainError("ACCOUNT_NOT_FOUND", "Tài khoản không tồn tại", 404)
            if not verify_password(current_password, locked.password_hash):
                raise DomainError("INVALID_PASSWORD", "Mật khẩu hiện tại không đúng", 400)
            locked.password_hash = hash_password(new_password)
            await self.session.execute(
                update(RefreshSession)
                .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
                .values(revoked_at=now)
            )
            append_audit_log(
                self.session,
                action="auth.password_changed",
                resource_type="user",
                resource_id=user_id,
                actor_user_id=user_id,
                organization_id=organization_id,
            )

