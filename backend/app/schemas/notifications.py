import uuid
from datetime import datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    computed_field,
    field_serializer,
    model_validator,
)

from app.models.market import Metal, RateType, RateUnit, TaxBasis
from app.models.notifications import AlertState, AlertTrigger, DeliveryStatus

Channel = Literal["inbox", "push"]
MAX_COOLDOWN_SECONDS = 7 * 24 * 3600


class AlertIn(BaseModel):
    """The inbox is always used; add "push" to `channels` to opt in to push."""

    label: str | None = Field(default=None, max_length=120)
    market_id: uuid.UUID
    metal: Metal
    fineness: int = Field(ge=1, le=1000)
    rate_type: RateType = RateType.indicative
    tax_basis: TaxBasis = TaxBasis.exclusive
    currency: str = Field(default="INR", min_length=3, max_length=3)
    trigger: AlertTrigger
    threshold: Decimal = Field(
        gt=0, max_digits=12, decimal_places=2,
        description="Price per unit, or a percentage when trigger is percent_change",
    )
    unit: RateUnit = RateUnit.g
    channels: list[Channel] = ["inbox"]
    cooldown_seconds: int = Field(default=3600, ge=0, le=MAX_COOLDOWN_SECONDS)
    expires_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def _check(self) -> Self:
        if self.trigger == AlertTrigger.percent_change and self.threshold > 100:
            raise ValueError("A percentage threshold cannot exceed 100")
        if self.expires_at and self.expires_at <= datetime.now(self.expires_at.tzinfo):
            raise ValueError("expires_at must be in the future")
        return self


class AlertPatch(BaseModel):
    """Only the fields sent are changed. Changing the condition restarts crossing detection."""

    label: str | None = Field(default=None, max_length=120)
    market_id: uuid.UUID | None = None
    metal: Metal | None = None
    fineness: int | None = Field(default=None, ge=1, le=1000)
    rate_type: RateType | None = None
    tax_basis: TaxBasis | None = None
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    trigger: AlertTrigger | None = None
    threshold: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    unit: RateUnit | None = None
    channels: list[Channel] | None = None
    cooldown_seconds: int | None = Field(default=None, ge=0, le=MAX_COOLDOWN_SECONDS)
    expires_at: AwareDatetime | None = None
    is_active: bool | None = None
    rearm: bool = Field(default=False, description="Re-arm now and clear the cooldown")

    @model_validator(mode="after")
    def _check(self) -> Self:
        for name in self.model_fields_set - {"label", "expires_at"}:
            if getattr(self, name) is None:
                raise ValueError(f"{name} cannot be null")
        if self.expires_at and self.expires_at <= datetime.now(self.expires_at.tzinfo):
            raise ValueError("expires_at must be in the future")
        return self


class AlertOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    label: str | None
    market_id: uuid.UUID
    metal: Metal
    fineness: int
    rate_type: RateType
    tax_basis: TaxBasis
    currency: str
    trigger: AlertTrigger
    threshold: Decimal
    unit: RateUnit
    channels: list[Channel]
    cooldown_seconds: int
    expires_at: datetime | None
    is_active: bool
    state: AlertState
    last_price_per_gram: Decimal | None
    last_evaluated_at: datetime | None
    last_triggered_at: datetime | None
    created_at: datetime
    updated_at: datetime

    @computed_field
    @property
    def baseline(self) -> Literal["prior_close"] | None:
        """What a percentage is measured against: the last quote before the market's current day."""
        return "prior_close" if self.trigger == AlertTrigger.percent_change else None

    @field_serializer("threshold", "last_price_per_gram")
    def _money(self, v: Decimal | None) -> str | None:
        return None if v is None else f"{v:.2f}"


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    category: str
    title: str
    body: str
    data: dict
    created_at: datetime
    read_at: datetime | None
    push_status: DeliveryStatus | None


class NotificationPage(BaseModel):
    items: list[NotificationOut]
    next_cursor: str | None
    unread_count: int
