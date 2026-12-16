"""Deterministic jewellery calculators (FR-03, FR-04, FR-05).

All money uses Decimal, never float. Rounding is explicit (ROUND_HALF_UP to 2 places for
currency, 3 places for weights) and every result carries its provenance and assumptions.
"""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

TROY_OZ_G = Decimal("31.1034768")
CARAT_G = Decimal("0.2")
UNIT_GRAMS = {"g": Decimal(1), "10g": Decimal(10), "kg": Decimal(1000), "troy_oz": TROY_OZ_G}
MONEY = Decimal("0.01")
WEIGHT = Decimal("0.001")
RATE = Decimal("0.000001")


class CalculationError(ValueError):
    def __init__(self, field_name: str, message: str):
        super().__init__(message)
        self.field = field_name
        self.message = message


def money(v: Decimal) -> Decimal:
    return v.quantize(MONEY, rounding=ROUND_HALF_UP)


def _positive(name: str, v: Decimal, allow_zero: bool = False) -> None:
    if v < 0 or (v == 0 and not allow_zero):
        raise CalculationError(name, f"{name} must be {'≥' if allow_zero else '>'} 0")


def _fineness(name: str, v: int) -> None:
    if not 1 <= v <= 1000:
        raise CalculationError(name, "fineness must be between 1 and 1000 parts per thousand")


def to_grams(weight: Decimal, unit: str) -> Decimal:
    if unit not in UNIT_GRAMS:
        raise CalculationError("unit", f"unsupported unit {unit}")
    return weight * UNIT_GRAMS[unit]


def rate_per_gram(rate: Decimal, unit: str) -> Decimal:
    if unit not in UNIT_GRAMS:
        raise CalculationError("rate_unit", f"unsupported unit {unit}")
    return rate / UNIT_GRAMS[unit]


# ---------------------------------------------------------------- FR-03 metal value
@dataclass
class MetalResult:
    rate_per_gram_reference: Decimal
    rate_per_gram_target: Decimal
    net_weight_g: Decimal
    fine_weight_g: Decimal
    metal_value: Decimal
    purity_adjusted: bool
    steps: list[str] = field(default_factory=list)


def metal_value(
    *,
    weight: Decimal,
    weight_unit: str,
    rate: Decimal,
    rate_unit: str,
    reference_fineness: int,
    target_fineness: int,
) -> MetalResult:
    """Value of `weight` of metal at `target_fineness`, given a rate quoted for `reference_fineness`.

    If the quote is already for the target purity (reference == target), it is applied as
    quoted, with no second purity factor (FR-03 business rule).
    """
    _positive("weight", weight)
    _positive("rate", rate)
    _fineness("reference_fineness", reference_fineness)
    _fineness("target_fineness", target_fineness)

    grams = to_grams(weight, weight_unit)
    ref_rate_g = rate_per_gram(rate, rate_unit)
    adjusted = reference_fineness != target_fineness
    target_rate_g = (
        ref_rate_g * Decimal(target_fineness) / Decimal(reference_fineness) if adjusted else ref_rate_g
    )
    fine = grams * Decimal(target_fineness) / Decimal(1000)
    value = money(grams * target_rate_g)

    steps = [f"Net weight = {grams.quantize(WEIGHT)} g"]
    if rate_unit != "g":
        steps.append(f"Rate per gram = {rate} / {UNIT_GRAMS[rate_unit]} g = {ref_rate_g.quantize(RATE)}")
    if adjusted:
        steps.append(
            f"Target rate = {ref_rate_g.quantize(RATE)} × {target_fineness}/{reference_fineness}"
            f" = {target_rate_g.quantize(RATE)} per g"
        )
    else:
        steps.append("Quote is for the target purity: applied as quoted, no purity factor")
    steps.append(f"Fine weight = {grams.quantize(WEIGHT)} × {target_fineness}/1000 = {fine.quantize(WEIGHT)} g")
    steps.append(f"Metal value = {grams.quantize(WEIGHT)} × {target_rate_g.quantize(RATE)} = {value}")

    return MetalResult(
        rate_per_gram_reference=ref_rate_g.quantize(RATE),
        rate_per_gram_target=target_rate_g.quantize(RATE),
        net_weight_g=grams.quantize(WEIGHT),
        fine_weight_g=fine.quantize(WEIGHT),
        metal_value=value,
        purity_adjusted=adjusted,
        steps=steps,
    )


# ---------------------------------------------------------------- FR-04 making charges
MAKING_METHODS = ("fixed", "per_gram", "percentage")


@dataclass
class MakingResult:
    method: str
    making_charge: Decimal
    wastage_charge: Decimal
    discount: Decimal
    total: Decimal
    steps: list[str] = field(default_factory=list)


def making_charge(
    *,
    method: str,
    metal_value: Decimal | None = None,
    net_weight_g: Decimal | None = None,
    gross_weight_g: Decimal | None = None,
    weight_basis: str = "net",
    fixed_amount: Decimal | None = None,
    per_gram_fee: Decimal | None = None,
    percentage: Decimal | None = None,
    wastage_percent: Decimal | None = None,
    wastage_basis: str = "value",
    rate_per_gram: Decimal | None = None,
    discount: Decimal = Decimal(0),
) -> MakingResult:
    """Making charge under one commercial policy. Wastage is stated separately and never
    double counted; the discount is applied to the making charge and capped at it."""
    if method not in MAKING_METHODS:
        raise CalculationError("method", f"method must be one of {', '.join(MAKING_METHODS)}")
    _positive("discount", discount, allow_zero=True)
    steps: list[str] = []

    if method == "fixed":
        if fixed_amount is None:
            raise CalculationError("fixed_amount", "fixed_amount is required for fixed method")
        _positive("fixed_amount", fixed_amount, allow_zero=True)
        charge = money(fixed_amount)
        steps.append(f"Fixed making charge = {charge}")
    elif method == "per_gram":
        if per_gram_fee is None:
            raise CalculationError("per_gram_fee", "per_gram_fee is required for per_gram method")
        _positive("per_gram_fee", per_gram_fee, allow_zero=True)
        if weight_basis not in ("net", "gross"):
            raise CalculationError("weight_basis", "weight_basis must be net or gross")
        w = net_weight_g if weight_basis == "net" else gross_weight_g
        if w is None:
            raise CalculationError(f"{weight_basis}_weight_g", f"{weight_basis} weight is required")
        _positive(f"{weight_basis}_weight_g", w)
        if net_weight_g is not None and gross_weight_g is not None and net_weight_g > gross_weight_g:
            raise CalculationError("net_weight_g", "net weight cannot exceed gross weight")
        charge = money(per_gram_fee * w)
        steps.append(f"Making = {per_gram_fee} × {w} g ({weight_basis}) = {charge}")
    else:
        if percentage is None or metal_value is None:
            raise CalculationError("percentage", "percentage and metal_value are required")
        _positive("percentage", percentage, allow_zero=True)
        _positive("metal_value", metal_value)
        charge = money(metal_value * percentage / Decimal(100))
        steps.append(f"Making = {metal_value} × {percentage}% = {charge}")

    wastage = Decimal("0.00")
    if wastage_percent:
        _positive("wastage_percent", wastage_percent)
        if wastage_basis == "value":
            if metal_value is None:
                raise CalculationError("metal_value", "metal_value is required for value wastage")
            wastage = money(metal_value * wastage_percent / Decimal(100))
            steps.append(f"Wastage (value) = {metal_value} × {wastage_percent}% = {wastage}")
        elif wastage_basis == "weight":
            if net_weight_g is None or rate_per_gram is None:
                raise CalculationError(
                    "rate_per_gram", "net_weight_g and rate_per_gram are required for weight wastage"
                )
            extra_g = net_weight_g * wastage_percent / Decimal(100)
            wastage = money(extra_g * rate_per_gram)
            steps.append(
                f"Wastage (weight) = {extra_g.quantize(WEIGHT)} g × {rate_per_gram} = {wastage}"
            )
        else:
            raise CalculationError("wastage_basis", "wastage_basis must be value or weight")

    applied_discount = money(min(discount, charge))
    if applied_discount:
        steps.append(f"Discount on making = {applied_discount} (capped at making charge)")
    total = money(charge + wastage - applied_discount)
    steps.append(f"Making + wastage − discount = {total}")
    return MakingResult(method, charge, wastage, applied_discount, total, steps)


# ---------------------------------------------------------------- FR-05 jewellery estimate
@dataclass
class TaxLine:
    name: str
    rate_percent: Decimal
    base: Decimal
    amount: Decimal


@dataclass
class EstimateResult:
    metal_value: Decimal
    stone_value: Decimal
    making: Decimal
    other_charges: Decimal
    discount: Decimal
    subtotal: Decimal
    taxes: list[TaxLine]
    total: Decimal
    steps: list[str] = field(default_factory=list)


def jewellery_estimate(
    *,
    gross_weight_g: Decimal,
    metal_lines: list[dict],
    stone_lines: list[dict],
    making: Decimal,
    other_charges: Decimal = Decimal(0),
    discount: Decimal = Decimal(0),
    tax_lines: list[dict] | None = None,
) -> EstimateResult:
    """Indicative pre-sales estimate. Subtotal = metal + stones + making + other − discount.
    Taxes only from explicitly supplied, versioned configuration; never final invoice tax."""
    _positive("gross_weight_g", gross_weight_g)
    steps: list[str] = []
    metal_total = Decimal(0)
    metal_weight = Decimal(0)
    for i, m in enumerate(metal_lines):
        r = metal_value(
            weight=Decimal(m["weight_g"]),
            weight_unit="g",
            rate=Decimal(m["rate"]),
            rate_unit=m.get("rate_unit", "g"),
            reference_fineness=int(m["reference_fineness"]),
            target_fineness=int(m["fineness"]),
        )
        metal_total += r.metal_value
        metal_weight += r.net_weight_g
        steps.append(f"Metal line {i + 1}: {r.metal_value}")

    stone_total = Decimal(0)
    stone_weight_g = Decimal(0)
    for i, s in enumerate(stone_lines):
        if "carat" in s and s.get("carat") is not None:
            ct = Decimal(s["carat"])
            _positive(f"stone_lines.{i}.carat", ct)
            v = money(ct * Decimal(s["rate_per_carat"]))
            stone_weight_g += ct * CARAT_G
        else:
            qty = Decimal(s["quantity"])
            _positive(f"stone_lines.{i}.quantity", qty)
            v = money(qty * Decimal(s["rate_per_piece"]))
            if s.get("weight_g") is not None:
                stone_weight_g += Decimal(s["weight_g"])
        stone_total += v
        steps.append(f"Stone line {i + 1}: {v}")

    if metal_weight > gross_weight_g:
        raise CalculationError("metal_lines", "metal weight cannot exceed gross weight")
    if metal_weight + stone_weight_g > gross_weight_g:
        raise CalculationError("stone_lines", "metal plus stone weight cannot exceed gross weight")

    _positive("making", making, allow_zero=True)
    _positive("other_charges", other_charges, allow_zero=True)
    _positive("discount", discount, allow_zero=True)
    pre = metal_total + stone_total + making + other_charges
    if discount > pre:
        raise CalculationError("discount", "discount cannot exceed the estimate before discount")
    subtotal = money(pre - discount)
    steps.append(
        f"Subtotal = {money(metal_total)} + {money(stone_total)} + {money(making)}"
        f" + {money(other_charges)} − {money(discount)} = {subtotal}"
    )

    taxes: list[TaxLine] = []
    for t in tax_lines or []:
        rate = Decimal(t["rate_percent"])
        _positive("tax_lines.rate_percent", rate, allow_zero=True)
        amt = money(subtotal * rate / Decimal(100))
        taxes.append(TaxLine(t["name"], rate, subtotal, amt))
        steps.append(f"{t['name']} @ {rate}% on {subtotal} = {amt}")
    total = money(subtotal + sum((t.amount for t in taxes), Decimal(0)))
    return EstimateResult(
        money(metal_total),
        money(stone_total),
        money(making),
        money(other_charges),
        money(discount),
        subtotal,
        taxes,
        total,
        steps,
    )
