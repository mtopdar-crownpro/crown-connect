from dataclasses import asdict

from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DB, CurrentUser
from app.core.errors import ApiError
from app.models.market import SavedCalculation
from app.schemas.calc import (
    JewelleryCalcIn,
    JewelleryCalcOut,
    MakingCalcIn,
    MakingCalcOut,
    MetalCalcIn,
    MetalCalcOut,
    SaveCalcIn,
)
from app.services import calculators as calc

router = APIRouter(tags=["calculators"])
DISCLAIMER = ("Indicative estimate only. Not a quotation or invoice; final price and tax are "
              "determined at billing.")


def _wrap(fn, **kw):
    try:
        return fn(**kw)
    except calc.CalculationError as e:
        raise ApiError(422, "CALCULATION_INVALID", e.message, [{"field": e.field,
                                                                "message": e.message}]) from e


@router.get("/calculator-config")
def calculator_config():
    return {
        "units": list(calc.UNIT_GRAMS), "troyOunceGrams": str(calc.TROY_OZ_G),
        "caratGrams": str(calc.CARAT_G),
        "commonFineness": {"gold": [999, 995, 916, 875, 750, 585, 375],
                           "silver": [999, 925, 800], "platinum": [950, 900]},
        "makingMethods": list(calc.MAKING_METHODS),
        "taxPresets": [{"version": "IN-GST-2024", "lines": [{"name": "GST", "rate_percent": "3"}],
                        "note": "Configurable preset; verify before use"}],
        "rounding": {"money": "0.01 half-up", "weight": "0.001 g"},
    }


@router.post("/calculations/metal", response_model=MetalCalcOut)
def calc_metal(body: MetalCalcIn):
    r = _wrap(calc.metal_value, weight=body.weight, weight_unit=body.weight_unit, rate=body.rate,
              rate_unit=body.rate_unit, reference_fineness=body.reference_fineness,
              target_fineness=body.target_fineness)
    return MetalCalcOut(**asdict(r), rate_source=body.rate_source)


@router.post("/calculations/making", response_model=MakingCalcOut)
def calc_making(body: MakingCalcIn):
    return MakingCalcOut(**asdict(_wrap(calc.making_charge, **body.model_dump())))


@router.post("/calculations/jewellery", response_model=JewelleryCalcOut)
def calc_jewellery(body: JewelleryCalcIn):
    d = body.model_dump()
    d.pop("category")
    r = _wrap(calc.jewellery_estimate, **d)
    return JewelleryCalcOut(**asdict(r), disclaimer=DISCLAIMER)


@router.get("/me/calculations")
def my_calculations(user: CurrentUser, db: DB):
    rows = db.scalars(select(SavedCalculation).where(SavedCalculation.user_id == user.id)
                      .order_by(SavedCalculation.created_at.desc()).limit(100))
    return [{"id": r.id, "kind": r.kind, "label": r.label, "request": r.request,
             "result": r.result, "created_at": r.created_at} for r in rows]


@router.post("/me/calculations", status_code=201)
def save_calculation(body: SaveCalcIn, user: CurrentUser, db: DB):
    row = SavedCalculation(user_id=user.id, **body.model_dump())
    db.add(row)
    db.commit()
    return {"id": row.id}
