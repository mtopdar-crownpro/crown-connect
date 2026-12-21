import uuid
from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import DB, CurrentUser
from app.core.errors import ApiError
from app.models.identity import User
from app.models.market import Market, RateQuote
from app.models.notifications import AlertRule, AlertState, AlertTrigger
from app.schemas.notifications import AlertIn, AlertOut, AlertPatch
from app.services import alerts as svc
from app.services.notifications import cancel_pending

router = APIRouter(tags=["alerts"])

QUOTE_FIELDS = {"market_id", "metal", "fineness", "rate_type", "tax_basis", "currency"}
CONDITION_FIELDS = QUOTE_FIELDS | {"trigger", "threshold", "unit"}


def _own_rule(db: Session, user: User, alert_id: uuid.UUID) -> AlertRule:
    """Locked, so an edit cannot interleave with evaluation of an incoming quote."""
    rule = db.scalar(select(AlertRule).where(AlertRule.id == alert_id,
                                             AlertRule.user_id == user.id).with_for_update())
    if not rule:
        raise ApiError(404, "NOT_FOUND", "Alert not found")
    return rule


def _supported_quote(db: Session, rule: AlertRule) -> RateQuote:
    """An alert on a rate the market never publishes would silently never fire."""
    market = db.get(Market, rule.market_id)
    if not market or not market.is_enabled:
        raise ApiError(404, "NOT_FOUND", "Market not found")
    quote = svc.latest_matching_quote(db, rule)
    if not quote:
        raise ApiError(422, "ALERT_UNSUPPORTED_QUOTE", "This market does not publish that rate")
    return quote


def _is_live(rule: AlertRule) -> bool:
    return rule.is_active and (rule.expires_at is None or rule.expires_at > datetime.now(UTC))


@router.get("/alerts", response_model=list[AlertOut])
def list_alerts(user: CurrentUser, db: DB):
    return db.scalars(select(AlertRule).where(AlertRule.user_id == user.id)
                      .order_by(AlertRule.created_at.desc())).all()


@router.post("/alerts", response_model=AlertOut, status_code=201)
def create_alert(body: AlertIn, user: CurrentUser, db: DB):
    rule = AlertRule(user_id=user.id, **body.model_dump())
    latest = _supported_quote(db, rule)
    db.add(rule)
    db.flush()
    svc.restart(db, rule, latest)
    db.commit()
    return rule


@router.patch("/alerts/{alert_id}", response_model=AlertOut)
def update_alert(alert_id: uuid.UUID, body: AlertPatch, user: CurrentUser, db: DB):
    rule = _own_rule(db, user, alert_id)
    data = body.model_dump(exclude_unset=True, exclude={"rearm"})
    was_live = _is_live(rule)
    changed = {k for k, v in data.items() if getattr(rule, k) != v}
    for k in changed:
        setattr(rule, k, data[k])
    if rule.trigger == AlertTrigger.percent_change and rule.threshold > 100:
        raise ApiError(422, "VALIDATION_FAILED", "A percentage threshold cannot exceed 100")
    if changed & CONDITION_FIELDS or (_is_live(rule) and not was_live):
        db.flush()
        db.expire(rule, ["market"])
        svc.restart(db, rule, _supported_quote(db, rule))
    if body.rearm:
        rule.state = AlertState.armed
        rule.last_triggered_at = None
    if not rule.is_active or "push" not in rule.channels:
        cancel_pending(db, rule.id)
    db.commit()
    return rule


@router.delete("/alerts/{alert_id}", status_code=204)
def delete_alert(alert_id: uuid.UUID, user: CurrentUser, db: DB):
    rule = _own_rule(db, user, alert_id)
    cancel_pending(db, rule.id)
    db.delete(rule)
    db.commit()
