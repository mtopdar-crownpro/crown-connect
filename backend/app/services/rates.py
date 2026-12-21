"""Rate ingestion, validation and retrieval (FR-01, FR-02)."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models.market import Market, QuoteStatus, RateProvider, RateQuote
from app.services.calculators import UNIT_GRAMS

FUTURE_TOLERANCE = timedelta(minutes=2)


@dataclass
class IngestResult:
    quote: RateQuote
    created: bool


def ingest_quote(db: Session, provider: RateProvider, market: Market, data: dict) -> IngestResult:
    """Validate and store a provider quote. Idempotent on (provider, provider_quote_id)."""
    existing = db.scalar(
        select(RateQuote).where(
            RateQuote.provider_id == provider.id,
            RateQuote.provider_quote_id == data["provider_quote_id"],
        )
    )
    if existing:
        return IngestResult(existing, False)

    if not provider.is_enabled or not market.is_enabled:
        raise ApiError(409, "SOURCE_DISABLED", "Provider or market is disabled")
    unit = data["unit"]
    if unit not in UNIT_GRAMS:
        raise ApiError(422, "RATE_INVALID_UNIT", f"Unsupported unit {unit}")
    price = Decimal(str(data["price"]))
    if price <= 0:
        raise ApiError(422, "RATE_INVALID_PRICE", "Price must be positive")
    as_of: datetime = data["as_of"]
    if as_of.tzinfo is None:
        raise ApiError(422, "RATE_INVALID_TIMESTAMP", "as_of must include a timezone")
    if as_of > datetime.now(UTC) + FUTURE_TOLERANCE:
        raise ApiError(422, "RATE_FUTURE_DATED", "Quote is dated in the future")
    fineness = int(data["fineness"])
    if not 1 <= fineness <= 1000:
        raise ApiError(422, "RATE_INVALID_PURITY", "Fineness must be 1..1000")

    quote = RateQuote(
        provider_id=provider.id,
        provider_quote_id=data["provider_quote_id"],
        market_id=market.id,
        metal=data["metal"],
        fineness=fineness,
        rate_type=data["rate_type"],
        currency=data.get("currency", "INR"),
        tax_basis=data["tax_basis"],
        raw_price=price,
        raw_unit=unit,
        price_per_gram=price / UNIT_GRAMS[unit],
        as_of=as_of,
        is_manual=data.get("is_manual", False),
        manual_reason=data.get("manual_reason"),
        raw_payload={k: str(v) for k, v in data.items()},
    )
    db.add(quote)
    db.flush()
    # Same transaction as the quote, so a stored quote is never left unevaluated (FR-13).
    from app.services.alerts import evaluate_quote  # alerts depends on this module

    evaluate_quote(db, quote)
    return IngestResult(quote, True)


def is_stale(quote: RateQuote, now: datetime | None = None) -> bool:
    now = now or datetime.now(UTC)
    return (now - quote.as_of).total_seconds() > quote.provider.stale_after_seconds


def latest_quotes(
    db: Session, market_id=None, metal: str | None = None, fineness: int | None = None
) -> list[RateQuote]:
    """Most recent published quote per (market, metal, fineness, rate type, tax basis)."""
    q = select(RateQuote).where(RateQuote.status == QuoteStatus.published)
    if market_id:
        q = q.where(RateQuote.market_id == market_id)
    if metal:
        q = q.where(RateQuote.metal == metal)
    if fineness:
        q = q.where(RateQuote.fineness == fineness)
    sub = q.with_only_columns(
        RateQuote.id,
        func.row_number()
        .over(
            partition_by=(
                RateQuote.market_id,
                RateQuote.metal,
                RateQuote.fineness,
                RateQuote.rate_type,
                RateQuote.tax_basis,
            ),
            order_by=RateQuote.as_of.desc(),
        )
        .label("rn"),
    ).subquery()
    ids = select(sub.c.id).where(sub.c.rn == 1)
    return list(
        db.scalars(
            select(RateQuote)
            .where(RateQuote.id.in_(ids))
            .order_by(RateQuote.metal, RateQuote.fineness.desc())
        )
    )


def history(
    db: Session, market_id, metal: str, fineness: int, since: datetime, until: datetime
) -> list[RateQuote]:
    return list(
        db.scalars(
            select(RateQuote)
            .where(
                RateQuote.market_id == market_id,
                RateQuote.metal == metal,
                RateQuote.fineness == fineness,
                RateQuote.status == QuoteStatus.published,
                RateQuote.as_of >= since,
                RateQuote.as_of <= until,
            )
            .order_by(RateQuote.as_of)
        )
    )
