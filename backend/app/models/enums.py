from __future__ import annotations

from enum import StrEnum


class UserRoleName(StrEnum):
    SUPER_ADMIN = "super_admin"
    ORGANIZATION_ADMIN = "organization_admin"
    BRANCH_MANAGER = "branch_manager"
    STAFF = "staff"


class TicketStatus(StrEnum):
    WAITING = "waiting"
    CALLING = "calling"
    SERVING = "serving"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    CANCELLED = "cancelled"
    EXPIRED = "expired"
    TRANSFERRED = "transferred"


TERMINAL_TICKET_STATUSES = {
    TicketStatus.COMPLETED,
    TicketStatus.CANCELLED,
    TicketStatus.EXPIRED,
    TicketStatus.TRANSFERRED,
}


class CounterStatus(StrEnum):
    CLOSED = "closed"
    AVAILABLE = "available"
    BUSY = "busy"
    PAUSED = "paused"


class NotificationStatus(StrEnum):
    PENDING = "pending"
    SENT = "sent"
    FAILED = "failed"

