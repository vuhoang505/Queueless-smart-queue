from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_principal
from app.core.database import get_db
from app.core.permissions import Principal
from app.core.rate_limit import rate_limit
from app.repositories.users import UserRepository
from app.schemas.auth import (
    ChangePasswordRequest,
    CurrentUserView,
    LoginRequest,
    RefreshRequest,
    TokenPair,
)
from app.schemas.common import MessageResponse
from app.services.auth import AuthService

router = APIRouter(prefix="/auth", tags=["Xác thực"])


def _client_context(request: Request) -> tuple[str | None, str | None]:
    ip = request.client.host if request.client else None
    return ip, request.headers.get("user-agent")


def _user_view(user) -> CurrentUserView:
    return CurrentUserView(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        organization_id=user.organization_id,
        roles=list(dict.fromkeys(assignment.role.name.value for assignment in user.role_assignments)),
        branch_ids=list(dict.fromkeys(
            assignment.branch_id for assignment in user.role_assignments if assignment.branch_id
        )),
    )


@router.post("/login", response_model=TokenPair, dependencies=[Depends(rate_limit)])
async def login(data: LoginRequest, request: Request, session: AsyncSession = Depends(get_db)) -> TokenPair:
    ip, agent = _client_context(request)
    pair = await AuthService(session).login(data.email, data.password, ip_address=ip, user_agent=agent)
    user = await UserRepository(session).by_email(data.email)
    assert user is not None
    return TokenPair(**asdict(pair), user=_user_view(user))


@router.post("/refresh", response_model=TokenPair, dependencies=[Depends(rate_limit)])
async def refresh(data: RefreshRequest, request: Request, session: AsyncSession = Depends(get_db)) -> TokenPair:
    ip, agent = _client_context(request)
    pair = await AuthService(session).rotate(data.refresh_token, ip_address=ip, user_agent=agent)
    from app.core.security import decode_auth_token
    import uuid

    user_id = uuid.UUID(decode_auth_token(pair.access_token, "access")["sub"])
    user = await UserRepository(session).by_id(user_id)
    assert user is not None
    return TokenPair(**asdict(pair), user=_user_view(user))


@router.post("/logout", response_model=MessageResponse)
async def logout(data: RefreshRequest, session: AsyncSession = Depends(get_db)) -> MessageResponse:
    await AuthService(session).logout(data.refresh_token)
    return MessageResponse(message="Đã đăng xuất")


@router.get("/me", response_model=CurrentUserView)
async def me(
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> CurrentUserView:
    user = await UserRepository(session).by_id(principal.user_id)
    assert user is not None
    return _user_view(user)


@router.post("/change-password", response_model=MessageResponse)
async def change_password(
    data: ChangePasswordRequest,
    principal: Principal = Depends(get_current_principal),
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await AuthService(session).change_password(
        principal.user_id,
        principal.organization_id,
        data.current_password,
        data.new_password,
    )
    return MessageResponse(message="Đã đổi mật khẩu; vui lòng đăng nhập lại")

