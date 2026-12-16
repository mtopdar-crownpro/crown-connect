import uuid
from datetime import UTC, datetime, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import select

from app.api.deps import DB, audit, require_roles
from app.core.errors import ApiError
from app.models.identity import PlatformRole, User
from app.models.market import Market, RateProvider, RateQuote
from app.schemas.market import HistoryPoint, ManualRateIn, MarketOut, QuoteOut
from app.services import rates as svc

router = APIRouter(tags=["rates"])

PERIODS = {"1d": timedelta(days=1), "7d": timedelta(days=7), "30d": timedelta(days=30),
           "90d": timedelta(days=90), "1y": timedelta(days=365)}


def to_out(q: RateQuote) -> QuoteOut:
    return QuoteOut(
        id=q.id, market_id=q.market_id, market_code=q.market.code, provider=q.provider.name,
        metal=q.metal, fineness=q.fineness, rate_type=q.rate_type, currency=q.currency,
        tax_basis=q.tax_basis, price_per_gram=round(q.price_per_gram, 2),
        price_per_10g=round(q.price_per_gram * 10, 2), raw_price=q.raw_price, raw_unit=q.raw_unit,
        as_of=q.as_of, received_at=q.received_at, is_manual=q.is_manual, stale=svc.is_stale(q),
    )


@router.get("/markets", response_model=list[MarketOut])
def list_markets(db: DB, city: str | None = None, state: str | None = None):
    q = select(Market).where(Market.is_enabled.is_(True)).order_by(Market.is_regional, Market.name)
    if city:
        q = q.where(Market.city.ilike(f"%{city}%"))
    if state:
        q = q.where(Market.state.ilike(f"%{state}%"))
    return db.scalars(q).all()


@router.get("/rates/latest", response_model=list[QuoteOut])
def latest(db: DB, marketId: uuid.UUID | None = None, metal: str | None = None,
           fineness: int | None = None):
    if marketId is None:
        national = db.scalar(select(Market).where(Market.is_regional.is_(False)).order_by(Market.code))
        marketId = national.id if national else None
    return [to_out(q) for q in svc.latest_quotes(db, marketId, metal, fineness)]


@router.get("/rates/history", response_model=list[HistoryPoint])
def rate_history(db: DB, marketId: uuid.UUID, metal: str, fineness: int,
                 period: Literal["1d", "7d", "30d", "90d", "1y"] = "30d"):
    now = datetime.now(UTC)
    rows = svc.history(db, marketId, metal, fineness, now - PERIODS[period], now)
    return [HistoryPoint(as_of=r.as_of, price_per_gram=round(r.price_per_gram, 2)) for r in rows]


@router.get("/rates/compare", response_model=list[QuoteOut])
def compare(db: DB, metal: str, fineness: int,
            marketIds: list[uuid.UUID] = Query(min_length=2, max_length=6)):
    """Like-for-like comparison only: same metal and fineness; tax basis and rate type are
    returned so clients never compare mismatched quotes (FR-02)."""
    out: list[QuoteOut] = []
    for mid in marketIds:
        out += [to_out(q) for q in svc.latest_quotes(db, mid, metal, fineness)]
    return out


@router.post("/admin/rates", response_model=QuoteOut, status_code=201)
def publish_manual_rate(body: ManualRateIn, db: DB, request: Request,
                        user: User = Depends(require_roles(PlatformRole.admin))):
    market = db.get(Market, body.market_id)
    if not market:
        raise ApiError(404, "NOT_FOUND", "Market not found")
    provider = db.scalar(select(RateProvider).where(RateProvider.code == "MANUAL"))
    if provider is None:
        provider = RateProvider(code="MANUAL", name="Crown Connect manual entry",
                                stale_after_seconds=86400)
        db.add(provider)
        db.flush()
    res = svc.ingest_quote(db, provider, market, {
        "provider_quote_id": f"manual-{uuid.uuid4().hex}", "metal": body.metal,
        "fineness": body.fineness, "rate_type": body.rate_type, "currency": body.currency,
        "tax_basis": body.tax_basis, "price": body.price, "unit": body.unit.value,
        "as_of": body.as_of, "is_manual": True, "manual_reason": body.reason,
    })
    audit(db, request, user, "rate.manual_publish", "rate_quote", res.quote.id,
          {"reason": body.reason, "price": str(body.price), "unit": body.unit.value})
    db.commit()
    return to_out(res.quote)
