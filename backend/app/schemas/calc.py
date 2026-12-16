from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field

Unit = Literal["g", "10g", "kg", "troy_oz"]


class MetalCalcIn(BaseModel):
    metal: Literal["gold", "silver", "platinum"] = "gold"
    weight: Decimal = Field(gt=0)
    weight_unit: Unit = "g"
    rate: Decimal = Field(gt=0)
    rate_unit: Unit = "g"
    reference_fineness: int = Field(ge=1, le=1000)
    target_fineness: int = Field(ge=1, le=1000)
    rate_source: Literal["feed", "manual"] = "manual"
    quote_id: str | None = None


class MetalCalcOut(BaseModel):
    rate_per_gram_reference: Decimal
    rate_per_gram_target: Decimal
    net_weight_g: Decimal
    fine_weight_g: Decimal
    metal_value: Decimal
    purity_adjusted: bool
    rate_source: str
    steps: list[str]


class MakingCalcIn(BaseModel):
    method: Literal["fixed", "per_gram", "percentage"]
    metal_value: Decimal | None = Field(default=None, gt=0)
    net_weight_g: Decimal | None = Field(default=None, gt=0)
    gross_weight_g: Decimal | None = Field(default=None, gt=0)
    weight_basis: Literal["net", "gross"] = "net"
    fixed_amount: Decimal | None = Field(default=None, ge=0)
    per_gram_fee: Decimal | None = Field(default=None, ge=0)
    percentage: Decimal | None = Field(default=None, ge=0, le=100)
    wastage_percent: Decimal | None = Field(default=None, ge=0, le=100)
    wastage_basis: Literal["value", "weight"] = "value"
    rate_per_gram: Decimal | None = Field(default=None, gt=0)
    discount: Decimal = Field(default=Decimal(0), ge=0)


class MakingCalcOut(BaseModel):
    method: str
    making_charge: Decimal
    wastage_charge: Decimal
    discount: Decimal
    total: Decimal
    steps: list[str]


class MetalLine(BaseModel):
    metal: Literal["gold", "silver", "platinum"] = "gold"
    weight_g: Decimal = Field(gt=0)
    fineness: int = Field(ge=1, le=1000)
    rate: Decimal = Field(gt=0)
    rate_unit: Unit = "g"
    reference_fineness: int = Field(ge=1, le=1000)


class StoneLine(BaseModel):
    description: str = Field(default="stone", max_length=80)
    carat: Decimal | None = Field(default=None, gt=0)
    rate_per_carat: Decimal | None = Field(default=None, ge=0)
    quantity: Decimal | None = Field(default=None, gt=0)
    rate_per_piece: Decimal | None = Field(default=None, ge=0)
    weight_g: Decimal | None = Field(default=None, gt=0)


class TaxLineIn(BaseModel):
    name: str = Field(max_length=40)
    rate_percent: Decimal = Field(ge=0, le=100)


class JewelleryCalcIn(BaseModel):
    category: str = Field(default="gold", max_length=40)
    gross_weight_g: Decimal = Field(gt=0)
    metal_lines: list[MetalLine] = Field(min_length=1)
    stone_lines: list[StoneLine] = []
    making: Decimal = Field(default=Decimal(0), ge=0)
    other_charges: Decimal = Field(default=Decimal(0), ge=0)
    discount: Decimal = Field(default=Decimal(0), ge=0)
    tax_lines: list[TaxLineIn] = []


class TaxLineOut(BaseModel):
    name: str
    rate_percent: Decimal
    base: Decimal
    amount: Decimal


class JewelleryCalcOut(BaseModel):
    metal_value: Decimal
    stone_value: Decimal
    making: Decimal
    other_charges: Decimal
    discount: Decimal
    subtotal: Decimal
    taxes: list[TaxLineOut]
    total: Decimal
    disclaimer: str
    steps: list[str]


class SaveCalcIn(BaseModel):
    kind: Literal["metal", "making", "jewellery"]
    label: str | None = Field(default=None, max_length=120)
    request: dict
    result: dict
