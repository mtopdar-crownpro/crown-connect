"""Durable inbox and push delivery queue (FR-13).

`notify` writes the inbox entry and queues push in the caller's transaction. `dispatch_due` sends
what is queued, re-checking opt-in and quiet hours at send time so late changes are respected.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.identity import User
from app.models.notifications import DeliveryStatus, Notification, NotificationDelivery
from app.schemas.identity import QuietHours

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 5
RETRY_BASE = timedelta(seconds=30)

RATE_ALERT = "rate_alert"
MARKETING = "marketing"  # needs marketing consent
SECURITY = "security"  # essential: ignores push opt-out and quiet hours


class PushSender(Protocol):
    """Implement this for a real provider such as FCM. Raise to have the send retried."""

    name: str

    def send(self, notification: Notification, key: str) -> None:
        """`key` is stable across retries; pass it to the provider as its idempotency key."""


class StubPushSender:
    """Stands in until a push provider is chosen. Nothing reaches a device."""

    name = "stub"

    def send(self, notification: Notification, key: str) -> None:
        log.info("push stub: notification=%s key=%s", notification.id, key)


def notify(
    db: Session, user: User, category: str, title: str, body: str, *, dedup_key: str,
    data: dict | None = None, push: bool = False, alert_rule_id: uuid.UUID | None = None,
) -> Notification | None:
    """Add an inbox entry once per (user, dedup_key). None if the user has not opted in."""
    if category == MARKETING and not user.marketing_consent:
        return None
    existing = db.scalar(
        select(Notification).where(
            Notification.user_id == user.id, Notification.dedup_key == dedup_key
        )
    )
    if existing:
        return existing
    n = Notification(user_id=user.id, category=category, title=title, body=body,
                     dedup_key=dedup_key, data=data or {}, alert_rule_id=alert_rule_id)
    if push and _push_allowed(user, category):
        n.deliveries.append(NotificationDelivery(channel="push"))
    db.add(n)
    db.flush()
    return n


def cancel_pending(db: Session, alert_rule_id: uuid.UUID) -> None:
    """Drop queued push for an alert the user has paused, deleted or taken off push."""
    db.execute(
        update(NotificationDelivery)
        .where(
            NotificationDelivery.status == DeliveryStatus.pending,
            NotificationDelivery.notification_id.in_(
                select(Notification.id).where(Notification.alert_rule_id == alert_rule_id)
            ),
        )
        .values(status=DeliveryStatus.cancelled)
        .execution_options(synchronize_session=False)
    )


def quiet_until(user: User, now: datetime) -> datetime | None:
    """End of the quiet window containing `now`, or None if outside quiet hours."""
    raw = (user.preferences or {}).get("quiet_hours")
    if not raw:
        return None
    try:
        quiet = QuietHours.model_validate(raw)
    except ValidationError:  # saved before the format was enforced
        log.warning("ignoring malformed quiet hours for user=%s", user.id)
        return None
    local = now.astimezone(ZoneInfo(quiet.timezone))
    clock = local.strftime("%H:%M")
    if quiet.start < quiet.end:
        inside = quiet.start <= clock < quiet.end
    else:
        inside = clock >= quiet.start or clock < quiet.end
    if not inside:
        return None
    hour, minute = map(int, quiet.end.split(":"))
    end = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if clock >= quiet.end:
        end += timedelta(days=1)
    return end.astimezone(UTC)


def _push_allowed(user: User, category: str) -> bool:
    if category == SECURITY:
        return True
    if (user.preferences or {}).get("push_enabled") is False:
        return False
    return category != MARKETING or user.marketing_consent


def dispatch_due(
    db: Session, sender: PushSender, now: datetime | None = None, limit: int = 100
) -> int:
    """Send due push deliveries and return how many were sent. Safe to run concurrently."""
    now = now or datetime.now(UTC)
    sent = 0
    for _ in range(limit):
        d = db.scalar(
            select(NotificationDelivery)
            .where(NotificationDelivery.status == DeliveryStatus.pending,
                   NotificationDelivery.next_attempt_at <= now)
            .order_by(NotificationDelivery.next_attempt_at)
            .limit(1)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if d is None:
            break
        sent += _attempt(db, d, sender, now)
        db.commit()  # one at a time, so a crash can repeat at most one send
    return sent


def _attempt(db: Session, d: NotificationDelivery, sender: PushSender, now: datetime) -> bool:
    n = d.notification
    user = db.get(User, n.user_id, populate_existing=True)
    if not user.is_active or not _push_allowed(user, n.category):
        d.status = DeliveryStatus.cancelled
        return False
    if n.category != SECURITY and (until := quiet_until(user, now)):
        d.next_attempt_at = until
        return False
    d.attempts += 1
    d.provider = sender.name
    try:
        sender.send(n, key=str(d.id))
    except Exception as exc:  # any provider error is retried, then given up on
        log.warning("push failed: delivery=%s attempt=%s", d.id, d.attempts, exc_info=True)
        d.last_error = f"{type(exc).__name__}: {exc}"[:300]
        if d.attempts >= MAX_ATTEMPTS:
            d.status = DeliveryStatus.failed
        else:
            d.next_attempt_at = now + RETRY_BASE * 2 ** (d.attempts - 1)
        return False
    d.status, d.sent_at, d.last_error = DeliveryStatus.sent, now, None
    return True
