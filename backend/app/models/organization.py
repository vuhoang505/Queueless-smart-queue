from __future__ import annotations

import uuid
from datetime import date, time

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import CounterStatus


class Organization(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "organizations"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True, nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Ho_Chi_Minh", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    branches: Mapped[list[Branch]] = relationship(back_populates="organization")
    services: Mapped[list[Service]] = relationship(back_populates="organization")


class Branch(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "branches"
    __table_args__ = (
        UniqueConstraint("organization_id", "slug"),
        CheckConstraint(
            "max_daily_tickets IS NULL OR max_daily_tickets > 0",
            name="positive_max_daily_tickets",
        ),
        CheckConstraint(
            "cancellation_cutoff_minutes >= 0",
            name="nonnegative_cancellation_cutoff",
        ),
        CheckConstraint("near_turn_threshold > 0", name="positive_near_turn_threshold"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    address: Mapped[str] = mapped_column(String(500), default="", nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Ho_Chi_Minh", nullable=False)
    phone: Mapped[str | None] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    accepts_walk_ins: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    queue_day_rollover: Mapped[time] = mapped_column(Time, default=time(0, 0), nullable=False)
    max_daily_tickets: Mapped[int | None] = mapped_column(Integer)
    cancellation_cutoff_minutes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    priority_enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    near_turn_threshold: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    notification_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="branches")
    counters: Mapped[list[Counter]] = relationship(back_populates="branch")
    business_hours: Mapped[list[BusinessHour]] = relationship(back_populates="branch")


class Service(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "services"
    __table_args__ = (
        UniqueConstraint("organization_id", "code"),
        CheckConstraint("estimated_minutes > 0", name="estimated_minutes_positive"),
        CheckConstraint("length(prefix) BETWEEN 1 AND 4", name="prefix_length"),
    )

    organization_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(40), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(String(1000), default="", nullable=False)
    prefix: Mapped[str] = mapped_column(String(4), nullable=False)
    estimated_minutes: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    daily_limit: Mapped[int | None] = mapped_column(Integer)
    default_priority: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    allow_cancellation: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    organization: Mapped[Organization] = relationship(back_populates="services")


class Counter(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "counters"
    __table_args__ = (UniqueConstraint("branch_id", "code"),)

    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    code: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[CounterStatus] = mapped_column(
        default=CounterStatus.CLOSED, nullable=False, index=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    accepts_new_tickets: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    branch: Mapped[Branch] = relationship(back_populates="counters")
    services: Mapped[list[CounterService]] = relationship(back_populates="counter")


class CounterService(Base):
    __tablename__ = "counter_services"

    counter_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("counters.id", ondelete="CASCADE"), primary_key=True
    )
    service_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("services.id", ondelete="CASCADE"), primary_key=True, index=True
    )

    counter: Mapped[Counter] = relationship(back_populates="services")
    service: Mapped[Service] = relationship()


class BusinessHour(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "business_hours"
    __table_args__ = (
        UniqueConstraint("branch_id", "weekday"),
        CheckConstraint("weekday BETWEEN 0 AND 6", name="weekday_range"),
        CheckConstraint("is_closed OR open_time < close_time", name="valid_open_range"),
    )

    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    weekday: Mapped[int] = mapped_column(Integer, nullable=False)
    open_time: Mapped[time] = mapped_column(Time, default=time(8, 0), nullable=False)
    close_time: Mapped[time] = mapped_column(Time, default=time(17, 0), nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    branch: Mapped[Branch] = relationship(back_populates="business_hours")


class Holiday(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "holidays"
    __table_args__ = (UniqueConstraint("branch_id", "holiday_date"),)

    branch_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("branches.id", ondelete="CASCADE"), index=True, nullable=False
    )
    holiday_date: Mapped[date] = mapped_column(Date, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    is_closed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    open_time: Mapped[time | None] = mapped_column(Time)
    close_time: Mapped[time | None] = mapped_column(Time)

