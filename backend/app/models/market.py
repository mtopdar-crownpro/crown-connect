"""Market & calculator service entities (FR-01, FR-02, FR-03)."""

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
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base
from app.models.common import IdMixin, TimestampMixin, utcnow


class Metal(str, enum.Enum):
    gold = "gold"
    silver = "silver"
    platinum = "platinum"


class RateUnit(str, enum.Enum):
    g = "g"
    g10 = "10g"
    kg = "kg"
    troy_oz = "troy_oz"


class RateType(str, enum.Enum):
    bid = "bid"
    ask = "ask"
    indicative = "indicative"


class TaxBasis(str, enum.Enum):
    exclusive = "tax_exclusive"
    inclusive = "tax_inclusive"


class QuoteStatus(str, enum.Enum):
    published = "published"
    rejected = "rejected"
    superseded = "superseded"


class Market(IdMixin, TimestampMixin, Base):
    __tablename__ = "markets"

    code: Mapped[str] = mapped_column(String(40), unique=True)  # e.g. IN-NATIONAL, IN-MH-MUMBAI
    name: Mapped[str] = mapped_column(String(120))
    country: Mapped[str] = mapped_column(String(2), default="IN")
    state: Mapped[str | None] = mapped_column(String(80))
    city: Mapped[str | None] = mapped_column(String(80))
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    is_regional: Mapped[bool] = mapped_column(Boolean, default=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class RateProvider(IdMixin, TimestampMixin, Base):
    __tablename__ = "rate_providers"

    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    licence_note: Mapped[str | None] = mapped_column(String(500))
    stale_after_seconds: Mapped[int] = mapped_column(Integer, default=300)
    reliability: Mapped[str] = mapped_column(String(20), default="standard")
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class RateQuote(IdMixin, Base):
    """One normalized, immutable quotation. Raw provider values are retained (FR-01)."""

    __tablename__ = "rate_quotes"
    __table_args__ = (UniqueConstraint("provider_id", "provider_quote_id"),)

    provider_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("rate_providers.id"))
    provider_quote_id: Mapped[str] = mapped_column(String(80))
    market_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("markets.id"), index=True)
    metal: Mapped[Metal] = mapped_column(Enum(Metal, name="metal"))
    fineness: Mapped[int] = mapped_column(Integer)  # parts per thousand: 999, 995, 916, 750 ...
    rate_type: Mapped[RateType] = mapped_column(Enum(RateType, name="rate_type"))
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    tax_basis: Mapped[TaxBasis] = mapped_column(Enum(TaxBasis, name="tax_basis"))
    # Normalized price per gram; Numeric to avoid binary floating point.
    price_per_gram: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    raw_price: Mapped[Decimal] = mapped_column(Numeric(18, 6))
    raw_unit: Mapped[RateUnit] = mapped_column(Enum(RateUnit, name="rate_unit"))
    as_of: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    status: Mapped[QuoteStatus] = mapped_column(
        Enum(QuoteStatus, name="quote_status"), default=QuoteStatus.published
    )
    is_manual: Mapped[bool] = mapped_column(Boolean, default=False)
    manual_reason: Mapped[str | None] = mapped_column(String(300))
    raw_payload: Mapped[dict] = mapped_column(JSON, default=dict)

    market: Mapped[Market] = relationship()
    provider: Mapped[RateProvider] = relationship()


class SavedCalculation(IdMixin, Base):
    __tablename__ = "saved_calculations"

    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[str] = mapped_column(String(20))  # metal | making | jewellery
    label: Mapped[str | None] = mapped_column(String(120))
    request: Mapped[dict] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
