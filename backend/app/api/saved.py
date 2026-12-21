"""A member's own saved news, events and videos (spec 7.2)."""

import uuid

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.api.content import Limit, event_out, get_visible, news_summary, video_summary
from app.api.deps import DB, CurrentUser
from app.core.errors import ApiError
from app.models.common import utcnow
from app.models.content import ContentItem, Event, LearningVideo, SavedItem, SavedType
from app.models.identity import User
from app.schemas.content import Page, SavedOut, SaveIn
from app.services.editorial import visible
from app.services.paging import paginate

router = APIRouter(prefix="/me/saved", tags=["saved"])

MODELS = {SavedType.news: ContentItem, SavedType.event: Event, SavedType.video: LearningVideo}


def _present(type_: SavedType, item, user: User):
    if type_ == SavedType.video:
        return video_summary(item, user)
    return event_out(item) if type_ == SavedType.event else news_summary(item)


def _to_out(row: SavedItem, item, user: User) -> SavedOut:
    return SavedOut(id=row.id, item_type=row.item_type, item_id=row.item_id,
                    saved_at=row.created_at, available=item is not None,
                    item=_present(row.item_type, item, user) if item is not None else None)


@router.get("", response_model=Page[SavedOut])
def list_saved(db: DB, user: CurrentUser, type: SavedType | None = None,
               cursor: str | None = None, limit: Limit = 20):
    stmt = select(SavedItem).where(SavedItem.user_id == user.id)
    if type:
        stmt = stmt.where(SavedItem.item_type == type)
    rows, following = paginate(db, stmt, SavedItem, SavedItem.created_at, lambda i: i.created_at,
                               cursor=cursor, limit=limit)
    found = {}
    now = utcnow()
    for type_, model in MODELS.items():
        ids = [r.item_id for r in rows if r.item_type == type_]
        if ids:
            found |= {(type_, i.id): i for i in
                      db.scalars(select(model).where(model.id.in_(ids), visible(model, now)))}
    return Page(items=[_to_out(r, found.get((r.item_type, r.item_id)), user) for r in rows],
                next_cursor=following)


@router.post("", response_model=SavedOut, status_code=201)
def save_item(body: SaveIn, db: DB, user: CurrentUser):
    """Saving the same item again returns the existing entry."""
    item = get_visible(db, MODELS[body.item_type], body.item_id)
    db.execute(insert(SavedItem).values(id=uuid.uuid4(), user_id=user.id, created_at=utcnow(),
                                        **body.model_dump()).on_conflict_do_nothing())
    db.commit()
    row = db.scalar(select(SavedItem).where(SavedItem.user_id == user.id,
                                            SavedItem.item_type == body.item_type,
                                            SavedItem.item_id == body.item_id))
    if row is None:  # removed from another device in between
        raise ApiError(409, "CONFLICT", "The item was removed while saving; try again")
    return _to_out(row, item, user)


@router.delete("/{saved_id}", status_code=204)
def remove_saved(saved_id: uuid.UUID, db: DB, user: CurrentUser):
    row = db.scalar(select(SavedItem).where(SavedItem.id == saved_id, SavedItem.user_id == user.id))
    if row is None:
        raise ApiError(404, "NOT_FOUND", "Saved item not found")
    db.delete(row)
    db.commit()
