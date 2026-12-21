import base64
import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Query
from sqlalchemy import func, select, tuple_

from app.api.deps import DB, CurrentUser
from app.core.errors import ApiError
from app.models.notifications import Notification
from app.schemas.notifications import NotificationOut, NotificationPage

router = APIRouter(tags=["notifications"])


def _encode(n: Notification) -> str:
    return base64.urlsafe_b64encode(f"{n.created_at.isoformat()}|{n.id}".encode()).decode()


def _decode(cursor: str) -> tuple[datetime, uuid.UUID]:
    try:
        at, _, nid = base64.urlsafe_b64decode(cursor).decode().partition("|")
        created = datetime.fromisoformat(at)
        if created.tzinfo is None:
            raise ValueError("cursor time has no timezone")
        return created, uuid.UUID(nid)
    except ValueError as exc:
        raise ApiError(422, "INVALID_CURSOR", "Cursor is not valid") from exc


@router.get("/notifications", response_model=NotificationPage)
def list_notifications(user: CurrentUser, db: DB, unread: bool = False,
                       cursor: str | None = None, limit: int = Query(default=20, ge=1, le=100)):
    """The signed-in user's inbox, newest first."""
    mine = Notification.user_id == user.id
    q = select(Notification).where(mine)
    if unread:
        q = q.where(Notification.read_at.is_(None))
    if cursor:
        q = q.where(tuple_(Notification.created_at, Notification.id) < _decode(cursor))
    rows = db.scalars(q.order_by(Notification.created_at.desc(), Notification.id.desc())
                      .limit(limit + 1)).all()
    page = rows[:limit]
    return NotificationPage(
        items=[NotificationOut.model_validate(n) for n in page],
        next_cursor=_encode(page[-1]) if len(rows) > limit else None,
        unread_count=db.scalar(select(func.count()).select_from(Notification)
                               .where(mine, Notification.read_at.is_(None))),
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(notification_id: uuid.UUID, user: CurrentUser, db: DB):
    n = db.scalar(select(Notification).where(Notification.id == notification_id,
                                             Notification.user_id == user.id))
    if not n:
        raise ApiError(404, "NOT_FOUND", "Notification not found")
    if n.read_at is None:
        n.read_at = datetime.now(UTC)
        db.commit()
    return n
