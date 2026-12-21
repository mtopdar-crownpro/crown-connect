"""Notification service entities: alert rules, inbox and push deliveries (FR-13)."""

import enum
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.common import IdMixin, TimestampMixin, utcnow
from app.models.identity import User
from app.models.market import Market, Metal, RateType, RateUnit, TaxBasis


class AlertTrigger(str, enum.Enum):
    above = "above"
    below = "below"
    percent_change = "percent_change"  # move in either direction from the prior published close


class AlertState(str, enum.Enum):
    pending = "pending"  # no fresh quote observed yet
    armed = "armed"  # condition not met; the next crossing fires
    triggered = "triggered"  # condition met; must cross back before it can fire again


class DeliveryStatus(str, enum.Enum):
    pending = "pending"
    sent = "sent"
    failed = "failed"  # retries exhausted
    cancelled = "cancelled"  # opted out, paused or deleted before sending


class AlertRule(IdMixin, TimestampMixin, Base):
    __tablename__ = "alert_rules"
    __table_args__ = (Index("ix_alert_rules_quote", "market_id", "metal", "fineness"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    label: Mapped[str | None] = mapped_column(String(120))

    # Quote dimensions: every one must match for a quote to be evaluated.
    market_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("markets.id"))
    metal: Mapped[Metal] = mapped_column(Enum(Metal, name="metal"))
    fineness: Mapped[int] = mapped_column(Integer)
    rate_type: Mapped[RateType] = mapped_column(Enum(RateType, name="rate_type"))
    tax_basis: Mapped[TaxBasis] = mapped_column(Enum(TaxBasis, name="tax_basis"))
    currency: Mapped[str] = mapped_column(String(3))

    trigger: Mapped[AlertTrigger] = mapped_column(Enum(AlertTrigger, name="alert_trigger"))
    # Price per `unit`, or a percentage for percent_change.
    threshold: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    unit: Mapped[RateUnit] = mapped_column(Enum(RateUnit, name="rate_unit"))
    channels: Mapped[list[str]] = mapped_column(JSON)
    cooldown_seconds: Mapped[int] = mapped_column(Integer)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    # Evaluation state.
    state: Mapped[AlertState] = mapped_column(
        Enum(AlertState, name="alert_state"), default=AlertState.pending
    )
    last_price_per_gram: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    last_quote_as_of: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    baseline_per_gram: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_triggered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
    market: Mapped[Market] = relationship()


class Notification(IdMixin, Base):
    """Durable inbox entry. Kept even if push fails or the alert is deleted."""

    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "dedup_key"),
        Index("ix_notifications_inbox", "user_id", "created_at", "id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    alert_rule_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("alert_rules.id", ondelete="SET NULL"), index=True
    )
    category: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(160))
    body: Mapped[str] = mapped_column(String(500))
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    dedup_key: Mapped[str] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship()
    deliveries: Mapped[list["NotificationDelivery"]] = relationship(
        back_populates="notification", lazy="selectin"
    )

    @property
    def push_status(self) -> DeliveryStatus | None:
        return next((d.status for d in self.deliveries if d.channel == "push"), None)


class NotificationDelivery(IdMixin, TimestampMixin, Base):
    """Outbox row for one notification on one external channel."""

    __tablename__ = "notification_deliveries"
    __table_args__ = (
        UniqueConstraint("notification_id", "channel"),
        Index("ix_notification_deliveries_due", "status", "next_attempt_at"),
    )

    notification_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("notifications.id", ondelete="CASCADE")
    )
    channel: Mapped[str] = mapped_column(String(20))
    status: Mapped[DeliveryStatus] = mapped_column(
        Enum(DeliveryStatus, name="delivery_status"), default=DeliveryStatus.pending
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    provider: Mapped[str | None] = mapped_column(String(40))
    last_error: Mapped[str | None] = mapped_column(String(300))

    notification: Mapped[Notification] = relationship(back_populates="deliveries")
