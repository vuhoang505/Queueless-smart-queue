import pytest

from app.core.errors import ConflictError, ForbiddenError
from app.core.permissions import Principal, RoleGrant
from app.models.enums import TicketStatus, UserRoleName
from app.services.state_machine import ensure_transition


def test_valid_ticket_transition() -> None:
    ensure_transition(TicketStatus.WAITING, TicketStatus.CALLING)
    ensure_transition(TicketStatus.CALLING, TicketStatus.SERVING)
    ensure_transition(TicketStatus.SERVING, TicketStatus.COMPLETED)


def test_terminal_ticket_cannot_transition() -> None:
    with pytest.raises(ConflictError) as error:
        ensure_transition(TicketStatus.COMPLETED, TicketStatus.WAITING)
    assert error.value.code == "INVALID_TICKET_TRANSITION"


def test_called_ticket_cannot_be_cancelled_by_customer_flow() -> None:
    with pytest.raises(ConflictError):
        ensure_transition(TicketStatus.CALLING, TicketStatus.CANCELLED)


def test_branch_scope_is_enforced() -> None:
    import uuid

    allowed = uuid.uuid4()
    denied = uuid.uuid4()
    principal = Principal(
        user_id=uuid.uuid4(),
        organization_id=uuid.uuid4(),
        grants=(RoleGrant(UserRoleName.STAFF, None, allowed),),
    )
    principal.require_branch(allowed)
    with pytest.raises(ForbiddenError):
        principal.require_branch(denied)


def test_organization_admin_needs_verified_branch_membership() -> None:
    import uuid

    organization_id = uuid.uuid4()
    own_branch = uuid.uuid4()
    other_branch = uuid.uuid4()
    principal = Principal(
        user_id=uuid.uuid4(),
        organization_id=organization_id,
        grants=(RoleGrant(UserRoleName.ORGANIZATION_ADMIN, organization_id, None),),
        allowed_branch_ids=frozenset({own_branch}),
    )
    principal.require_branch(own_branch)
    with pytest.raises(ForbiddenError):
        principal.require_branch(other_branch)

