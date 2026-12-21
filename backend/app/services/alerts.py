"""Rate alert evaluation (FR-13): fire on crossing, re-arm on crossing back."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models.identity import User
from app.models.market import QuoteStatus, RateQuote
from app.models.notifications import AlertRule, AlertState, AlertTrigger
from app.services.calculators import UNIT_GRAMS
from app.services.notifications import RATE_ALERT, notify
from app.services.rates import is_stale

SIX_DP = Decimal("0.000001")  # precision prices are stored at


def _matching_quotes(rule: AlertRule):
    return select(RateQuote).where(
        RateQuote.status == QuoteStatus.published,
        RateQuote.market_id == rule.market_id,
        RateQuote.metal == rule.metal,
        RateQuote.fineness == rule.fineness,
        RateQuote.rate_type == rule.rate_type,
        RateQuote.tax_basis == rule.tax_basis,
        RateQuote.currency == rule.currency,
    ).order_by(RateQuote.as_of.desc()).limit(1)


def latest_matching_quote(db: Session, rule: AlertRule) -> RateQuote | None:
    return db.scalar(_matching_quotes(rule))


def _prior_close(db: Session, rule: AlertRule, as_of: datetime) -> Decimal | None:
    """Last matching price published before the market's local day containing `as_of`."""
    local = as_of.astimezone(ZoneInfo(rule.market.timezone))
    day_start = local.replace(hour=0, minute=0, second=0, microsecond=0)
    quote = db.scalar(_matching_quotes(rule).where(RateQuote.as_of < day_start))
    return quote.price_per_gram if quote else None


def _change_percent(price: Decimal, baseline: Decimal) -> Decimal:
    return (price - baseline) / baseline * 100


def _is_met(rule: AlertRule, price: Decimal, baseline: Decimal | None) -> bool:
    if rule.trigger == AlertTrigger.percent_change:
        return abs(_change_percent(price, baseline)) >= rule.threshold
    threshold = (rule.threshold / UNIT_GRAMS[rule.unit.value]).quantize(SIX_DP)
    return price >= threshold if rule.trigger == AlertTrigger.above else price <= threshold


def _observe(db: Session, rule: AlertRule, quote: RateQuote, now: datetime) -> bool:
    """Record a fresh quote on the rule. True if the price crossed into the condition."""
    price = quote.price_per_gram.quantize(SIX_DP)
    baseline = None
    if rule.trigger == AlertTrigger.percent_change:
        baseline = _prior_close(db, rule, quote.as_of)
        if baseline is None:
            return False
        if rule.state == AlertState.triggered and baseline != rule.baseline_per_gram:
            rule.state = AlertState.armed  # a new close is a new reference point
    met = _is_met(rule, price, baseline)
    crossed = met and rule.state == AlertState.armed
    rule.state = AlertState.triggered if met else AlertState.armed
    rule.last_price_per_gram = price
    rule.baseline_per_gram = baseline
    rule.last_quote_as_of = quote.as_of
    rule.last_evaluated_at = now
    return crossed


def restart(db: Session, rule: AlertRule, latest: RateQuote | None) -> None:
    """Start crossing detection afresh from the latest quote, without firing."""
    rule.state = AlertState.pending
    rule.last_price_per_gram = rule.baseline_per_gram = None
    rule.last_quote_as_of = rule.last_evaluated_at = None
    now = datetime.now(UTC)
    if latest and not is_stale(latest, now):
        _observe(db, rule, latest, now)


def evaluate_quote(db: Session, quote: RateQuote) -> None:
    """Evaluate every live rule matching a newly stored quote, in the caller's transaction."""
    now = datetime.now(UTC)
    if quote.status != QuoteStatus.published or is_stale(quote, now):
        return
    rules = db.scalars(
        select(AlertRule)
        .join(User, User.id == AlertRule.user_id)
        .where(
            AlertRule.market_id == quote.market_id,
            AlertRule.metal == quote.metal,
            AlertRule.fineness == quote.fineness,
            AlertRule.rate_type == quote.rate_type,
            AlertRule.tax_basis == quote.tax_basis,
            AlertRule.currency == quote.currency,
            AlertRule.is_active.is_(True),
            User.is_active.is_(True),
            or_(AlertRule.expires_at.is_(None), AlertRule.expires_at > now),
            # Late arrivals must not move a rule backwards in time.
            or_(AlertRule.last_quote_as_of.is_(None), AlertRule.last_quote_as_of <= quote.as_of),
        )
        .order_by(AlertRule.id)  # consistent lock order across concurrent quotes
        .with_for_update(of=AlertRule)
        .execution_options(populate_existing=True)
    ).all()
    for rule in rules:
        if not _observe(db, rule, quote, now):
            continue
        cooldown = timedelta(seconds=rule.cooldown_seconds)
        if rule.last_triggered_at and now - rule.last_triggered_at < cooldown:
            continue
        rule.last_triggered_at = now
        _notify_owner(db, rule, quote)
    db.flush()


def _notify_owner(db: Session, rule: AlertRule, quote: RateQuote) -> None:
    grams = UNIT_GRAMS[rule.unit.value]
    unit, cur = rule.unit.value, rule.currency
    price = rule.last_price_per_gram * grams
    data = {
        "alert_id": str(rule.id), "quote_id": str(quote.id), "market_id": str(rule.market_id),
        "market_code": rule.market.code, "metal": rule.metal.value, "fineness": rule.fineness,
        "rate_type": rule.rate_type.value, "tax_basis": rule.tax_basis.value, "currency": cur,
        "unit": unit, "price": f"{price:.2f}", "trigger": rule.trigger.value,
        "threshold": f"{rule.threshold:.2f}", "as_of": quote.as_of.isoformat(),
        "provider": quote.provider.name, "is_manual": quote.is_manual,
    }
    what = f"{rule.metal.value.capitalize()} {rule.fineness}"
    if rule.trigger == AlertTrigger.percent_change:
        change = _change_percent(rule.last_price_per_gram, rule.baseline_per_gram)
        data |= {"baseline": "prior_close", "change_percent": f"{change:.2f}",
                 "baseline_price": f"{rule.baseline_per_gram * grams:.2f}"}
        title = f"{what} moved {change:+.2f}%"
        reason = f"{change:+.2f}% from the previous close"
    else:
        title = f"{what} is {rule.trigger.value} your alert price"
        reason = f"your alert was set at {cur} {rule.threshold:,.2f}"
    at = quote.as_of.astimezone(ZoneInfo(rule.market.timezone))
    text = (f"{rule.market.name}: {cur} {price:,.2f} per {unit.replace('_', ' ')} at "
            f"{at:%H:%M on %d %b %Y}; {reason}.")
    notify(db, rule.user, RATE_ALERT, title, text, dedup_key=f"rate_alert:{rule.id}:{quote.id}",
           data=data, push="push" in rule.channels, alert_rule_id=rule.id)
