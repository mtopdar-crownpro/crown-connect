import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from app.models.market import Metal, RateType, RateUnit, TaxBasis


class MarketOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    code: str
    name: str
    country: str
    state: str | None
    city: str | None
    timezone: str
    is_regional: bool


class QuoteOut(BaseModel):
    id: uuid.UUID
    market_id: uuid.UUID
    market_code: str
    provider: str
    metal: Metal
    fineness: int
    rate_type: RateType
    currency: str
    tax_basis: TaxBasis
    price_per_gram: Decimal
    price_per_10g: Decimal
    raw_price: Decimal
    raw_unit: RateUnit
    as_of: datetime
    received_at: datetime
    is_manual: bool
    stale: bool


class HistoryPoint(BaseModel):
    as_of: datetime
    price_per_gram: Decimal


class ManualRateIn(BaseModel):
    """Admin-published manual quote; always labelled manual with a reason (FR-01)."""

    market_id: uuid.UUID
    metal: Metal
    fineness: int = Field(ge=1, le=1000)
    rate_type: RateType = RateType.indicative
    currency: str = Field(default="INR", min_length=3, max_length=3)
    tax_basis: TaxBasis = TaxBasis.exclusive
    price: Decimal = Field(gt=0)
    unit: RateUnit = RateUnit.g10
    as_of: datetime
    reason: str = Field(min_length=3, max_length=300)


class ProviderQuoteIn(BaseModel):
    provider_quote_id: str = Field(min_length=1, max_length=80)
    market_code: str
    metal: Metal
    fineness: int = Field(ge=1, le=1000)
    rate_type: RateType
    currency: str = Field(default="INR", min_length=3, max_length=3)
    tax_basis: TaxBasis
    price: Decimal = Field(gt=0)
    unit: str
    as_of: datetime
