from __future__ import annotations

from datetime import datetime
from ipaddress import IPv4Address, IPv6Address

from sqlalchemy import (
    BigInteger, Boolean, CheckConstraint, Column, DateTime, ForeignKey,
    Identity, Index, String, Table, Text, UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def primary_id():
    return mapped_column(BigInteger, Identity(), primary_key=True)


def created_timestamp():
    return mapped_column(DateTime(timezone=True), server_default=func.now())


alert_events = Table(
    "alert_events", Base.metadata,
    Column("alert_id", BigInteger, ForeignKey("alerts.id", ondelete="CASCADE"), primary_key=True),
    Column("event_id", BigInteger, ForeignKey("events.id", ondelete="RESTRICT"), primary_key=True),
    Index("ix_alert_events_event_id", "event_id"),
)


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = primary_id()
    username: Mapped[str] = mapped_column(String(128), unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_timestamp()
    role: Mapped[str] = mapped_column(String(16), server_default="viewer")
    active: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    force_change: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    last_login: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    assigned_alerts: Mapped[list[Alert]] = relationship(back_populates="assignee", passive_deletes=True, foreign_keys="Alert.assignee_id")


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (
        UniqueConstraint("source", "source_event_id", name="uq_events_source_identity"),
        Index("ix_events_type_occurred", "event_type", "occurred_at"),
        Index("ix_events_occurred_at", "occurred_at"),
        Index("ix_events_host", "host"),
        Index("ix_events_correlation", "source", "host", "event_type", "occurred_at"),
        CheckConstraint("severity IN ('info','low','medium','high','critical')", name="ck_events_severity"),
    )

    id: Mapped[int] = primary_id()
    source: Mapped[str] = mapped_column(String(128))
    source_event_id: Mapped[str] = mapped_column(String(128))
    event_type: Mapped[str] = mapped_column(String(96))
    message: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = created_timestamp()
    host: Mapped[str | None] = mapped_column(String(253))
    severity: Mapped[str | None] = mapped_column(String(16))
    username: Mapped[str | None] = mapped_column(String(128))
    source_ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    raw_metadata: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    alerts: Mapped[list[Alert]] = relationship(
        secondary=alert_events, back_populates="events", viewonly=True
    )


class DetectionRule(Base):
    __tablename__ = "detection_rules"

    id: Mapped[int] = primary_id()
    code: Mapped[str] = mapped_column(String(96), unique=True)
    name: Mapped[str | None] = mapped_column(String(160))
    severity: Mapped[str | None] = mapped_column(String(16))
    config: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    description: Mapped[str] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    created_at: Mapped[datetime] = created_timestamp()
    alerts: Mapped[list[Alert]] = relationship(back_populates="rule", passive_deletes="all")


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("severity IN ('low','medium','high','critical')", name="ck_alerts_severity"),
        CheckConstraint("status IN ('open','acknowledged','resolved')", name="ck_alerts_status"),
        Index("ix_alerts_status_created", "status", "created_at"),
        Index("ix_alerts_rule_id", "rule_id"),
        Index("ix_alerts_incident", "source", "host", "rule_id", "last_match_at"),
        Index("ix_alerts_assignee_id", "assignee_id"),
    )

    id: Mapped[int] = primary_id()
    rule_id: Mapped[int] = mapped_column(ForeignKey("detection_rules.id", ondelete="RESTRICT"))
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    severity: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), server_default="open")
    title: Mapped[str | None] = mapped_column(String(160))
    source: Mapped[str | None] = mapped_column(String(128))
    host: Mapped[str | None] = mapped_column(String(253))
    username: Mapped[str | None] = mapped_column(String(128))
    source_ip: Mapped[IPv4Address | IPv6Address | None] = mapped_column(INET)
    first_match_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_match_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correlation_keys: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    acknowledged_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    resolved_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_notes: Mapped[str | None] = mapped_column(String(1000))
    reason: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = created_timestamp()
    rule: Mapped[DetectionRule] = relationship(back_populates="alerts")
    assignee: Mapped[User | None] = relationship(back_populates="assigned_alerts", foreign_keys=[assignee_id])
    events: Mapped[list[Event]] = relationship(secondary=alert_events, passive_deletes=True)

user_sessions = Table(
    "user_sessions", Base.metadata,
    Column("digest", String(64), primary_key=True),
    Column("user_id", BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
    *(Column(name, DateTime(timezone=True), nullable=False) for name in ("issued_at", "idle_until", "expires_at")),
    Index("ix_user_sessions_user", "user_id"),
    Index("ix_user_sessions_idle", "idle_until"),
)

audit_log = Table(
    "audit_log", Base.metadata,
    Column("id", BigInteger, Identity(), primary_key=True),
    Column("occurred_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
    Column("actor_id", BigInteger, ForeignKey("users.id", ondelete="SET NULL")),
    Column("action", String(64), nullable=False),
    Column("target", String(160), nullable=False),
    Column("outcome", String(16), nullable=False),
    Column("context", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
    Column("details", JSONB, nullable=False, server_default=text("'{}'::jsonb")),
)
