from __future__ import annotations

from app.core.errors import ConflictError
from app.models.enums import TicketStatus

ALLOWED_TRANSITIONS: dict[TicketStatus, set[TicketStatus]] = {
    TicketStatus.WAITING: {
        TicketStatus.CALLING,
        TicketStatus.CANCELLED,
        TicketStatus.EXPIRED,
        TicketStatus.TRANSFERRED,
    },
    TicketStatus.CALLING: {
        TicketStatus.SERVING,
        TicketStatus.SKIPPED,
        TicketStatus.TRANSFERRED,
    },
    TicketStatus.SERVING: {TicketStatus.COMPLETED, TicketStatus.TRANSFERRED},
    TicketStatus.SKIPPED: {
        TicketStatus.WAITING,
        TicketStatus.CANCELLED,
        TicketStatus.EXPIRED,
    },
    TicketStatus.COMPLETED: set(),
    TicketStatus.CANCELLED: set(),
    TicketStatus.EXPIRED: set(),
    TicketStatus.TRANSFERRED: set(),
}


def ensure_transition(current: TicketStatus, target: TicketStatus) -> None:
    if target not in ALLOWED_TRANSITIONS[current]:
        raise ConflictError(
            "INVALID_TICKET_TRANSITION",
            f"Không thể chuyển vé từ trạng thái {current.value} sang {target.value}",
        )

