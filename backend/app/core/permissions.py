from __future__ import annotations

import uuid
from dataclasses import dataclass

from app.core.errors import ForbiddenError
from app.models.enums import UserRoleName


@dataclass(frozen=True, slots=True)
class RoleGrant:
    name: UserRoleName
    organization_id: uuid.UUID | None
    branch_id: uuid.UUID | None


@dataclass(frozen=True, slots=True)
class Principal:
    user_id: uuid.UUID
    organization_id: uuid.UUID | None
    grants: tuple[RoleGrant, ...]
    allowed_branch_ids: frozenset[uuid.UUID] = frozenset()

    @property
    def is_super_admin(self) -> bool:
        return any(grant.name == UserRoleName.SUPER_ADMIN for grant in self.grants)

    def require_any_role(self, *roles: UserRoleName) -> None:
        if self.is_super_admin:
            return
        if not any(grant.name in roles for grant in self.grants):
            raise ForbiddenError("ROLE_REQUIRED", "Vai trò hiện tại không được phép thao tác")

    def require_organization(self, organization_id: uuid.UUID) -> None:
        if self.is_super_admin:
            return
        if self.organization_id != organization_id:
            raise ForbiddenError("ORGANIZATION_ACCESS_DENIED", "Không thể truy cập tổ chức khác")

    def require_branch(self, branch_id: uuid.UUID) -> None:
        if self.is_super_admin:
            return
        if branch_id not in self.allowed_branch_ids and not any(
            grant.branch_id == branch_id for grant in self.grants
        ):
            raise ForbiddenError("BRANCH_ACCESS_DENIED", "Bạn không được phân quyền tại chi nhánh này")

