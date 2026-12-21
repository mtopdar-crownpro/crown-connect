"""Public news (FR-06), events (FR-07) and learning videos (FR-14)."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal, TypeVar
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Query
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.api.deps import DB, CurrentUser, OptionalUser
from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.common import utcnow
from app.models.content import (
    ContentItem,
    Event,
    EventCategory,
    EventStatus,
    LearningCategory,
    LearningVideo,
    NewsTopic,
    VideoProgress,
)
from app.models.identity import User
from app.schemas.content import (
    EventOut,
    Language,
    MyLearningOut,
    NewsOut,
    NewsSummary,
    Page,
    ProgressIn,
    ProgressOut,
    PublicOut,
    VideoOut,
    VideoSummary,
)
from app.services.editorial import visible
from app.services.paging import paginate

router = APIRouter()
Limit = Annotated[int, Query(ge=1, le=100)]
Search = Annotated[str | None, Query(min_length=1, max_length=100)]
_NO_DATE = datetime(9999, 1, 1, tzinfo=UTC)  # events with dates to be confirmed sort last
_NO_POSITION = 1_000_000
P = TypeVar("P", bound=PublicOut)


def get_visible(db: Session, model: Any, id_: uuid.UUID) -> Any:
    item = db.scalar(select(model).where(model.id == id_, visible(model, utcnow())))
    if item is None:  # the same answer for drafts and unknown ids, so drafts cannot be probed
        raise ApiError(404, "NOT_FOUND", "Item not found")
    return item


def _public(schema: type[P], item: Any, **extra: Any) -> P:
    data = {n: getattr(item, n) for n in schema.model_fields if n not in extra and hasattr(item, n)}
    # The stored updated_at also moves on internal edits; readers get the last public change.
    data["updated_at"] = item.corrected_at or item.published_at
    return schema(**data | extra)


def news_summary(item: ContentItem) -> NewsSummary:
    return _public(NewsSummary, item)


def event_out(item: Event) -> EventOut:
    zone = ZoneInfo(item.timezone)
    return _public(
        EventOut, item,
        starts_at_local=item.starts_at.astimezone(zone) if item.starts_at else None,
        ends_at_local=item.ends_at.astimezone(zone) if item.ends_at else None,
        has_ended=item.ends_at is not None and item.ends_at < utcnow(),
    )


def video_summary(item: LearningVideo, user: User | None) -> VideoSummary:
    return _public(VideoSummary, item, sign_in_required=user is None and not item.guest_access)


@router.get("/content", response_model=Page[NewsSummary], tags=["news"])
def list_content(db: DB, type: Literal["news"] = "news", topic: NewsTopic | None = None,
                 language: Language | None = None, sponsored: bool | None = None,
                 q: Search = None, cursor: str | None = None, limit: Limit = 20):
    """Newest first. Sponsored posts are always labelled and can be filtered in or out."""
    stmt = select(ContentItem).where(visible(ContentItem, utcnow()), ContentItem.type == type)
    if topic:
        stmt = stmt.where(ContentItem.topic == topic)
    if language:
        stmt = stmt.where(ContentItem.language == language)
    if sponsored is not None:
        stmt = stmt.where(ContentItem.is_sponsored.is_(sponsored))
    if q:
        stmt = stmt.where(or_(ContentItem.title.icontains(q, autoescape=True),
                              ContentItem.summary.icontains(q, autoescape=True)))
    rows, following = paginate(db, stmt, ContentItem, ContentItem.published_at,
                               lambda i: i.published_at, cursor=cursor, limit=limit)
    return Page(items=[news_summary(i) for i in rows], next_cursor=following)


@router.get("/content/{item_id}", response_model=NewsOut, tags=["news"])
def get_content(item_id: uuid.UUID, db: DB):
    return _public(NewsOut, get_visible(db, ContentItem, item_id))


@router.get("/events", response_model=Page[EventOut], tags=["events"])
def list_events(db: DB, city: Search = None,
                country: Annotated[str | None, Query(pattern="^[A-Z]{2}$")] = None,
                category: EventCategory | None = None, status: EventStatus | None = None,
                language: Language | None = None,
                date_from: Annotated[date | None, Query(alias="from")] = None,
                date_to: Annotated[date | None, Query(alias="to")] = None,
                include_past: bool = False, q: Search = None, cursor: str | None = None,
                limit: Limit = 20):
    """Soonest first; events that ended are archived unless include_past is set. Dates are
    calendar days in each event's own timezone and match any event running on those days."""
    if date_from and date_to and date_to < date_from:
        raise ApiError(422, "VALIDATION_FAILED", "Request validation failed",
                       [{"field": "to", "message": "Must not be before 'from'"}])
    now = utcnow()
    stmt = select(Event).where(visible(Event, now))
    if not include_past:
        stmt = stmt.where(or_(Event.ends_at.is_(None), Event.ends_at >= now))
    if city:
        stmt = stmt.where(Event.city.icontains(city, autoescape=True))
    if country:
        stmt = stmt.where(Event.country == country)
    if category:
        stmt = stmt.where(Event.category == category)
    if status:
        stmt = stmt.where(Event.event_status == status)
    if language:
        stmt = stmt.where(Event.language == language)
    if date_from:
        stmt = stmt.where(Event.ends_on >= date_from)
    if date_to:
        stmt = stmt.where(Event.starts_on <= date_to)
    if q:
        stmt = stmt.where(or_(Event.title.icontains(q, autoescape=True),
                              Event.summary.icontains(q, autoescape=True)))
    rows, following = paginate(db, stmt, Event, func.coalesce(Event.starts_at, _NO_DATE),
                               lambda i: i.starts_at or _NO_DATE, cursor=cursor, limit=limit,
                               descending=False)
    return Page(items=[event_out(i) for i in rows], next_cursor=following)


@router.get("/events/{item_id}", response_model=EventOut, tags=["events"])
def get_event(item_id: uuid.UUID, db: DB):
    return event_out(get_visible(db, Event, item_id))


@router.get("/learning", response_model=Page[VideoSummary], tags=["learning"])
def list_learning(db: DB, user: OptionalUser, category: LearningCategory | None = None,
                  language: Language | None = None, playlist: Search = None, q: Search = None,
                  cursor: str | None = None, limit: Limit = 20):
    """Newest first, or in lesson order when a playlist is chosen."""
    stmt = select(LearningVideo).where(visible(LearningVideo, utcnow()))
    if category:
        stmt = stmt.where(LearningVideo.category == category)
    if language:
        stmt = stmt.where(LearningVideo.language == language)
    if q:
        stmt = stmt.where(or_(LearningVideo.title.icontains(q, autoescape=True),
                              LearningVideo.description.icontains(q, autoescape=True)))
    if playlist:
        rows, following = paginate(
            db, stmt.where(LearningVideo.playlist == playlist), LearningVideo,
            func.coalesce(LearningVideo.playlist_position, _NO_POSITION),
            lambda i: i.playlist_position or _NO_POSITION,
            cursor=cursor, limit=limit, descending=False, sort_type=int)
    else:
        rows, following = paginate(db, stmt, LearningVideo, LearningVideo.published_at,
                                   lambda i: i.published_at, cursor=cursor, limit=limit)
    return Page(items=[video_summary(i, user) for i in rows], next_cursor=following)


def _own_progress(db: Session, user: User, video_id: uuid.UUID) -> VideoProgress | None:
    return db.scalar(select(VideoProgress).where(VideoProgress.user_id == user.id,
                                                 VideoProgress.video_id == video_id))


@router.get("/learning/{item_id}", response_model=VideoOut, tags=["learning"])
def get_learning(item_id: uuid.UUID, db: DB, user: OptionalUser):
    """Members-only videos are described to guests, but without any link to the video itself."""
    item = get_visible(db, LearningVideo, item_id)
    locked = user is None and not item.guest_access
    hidden = dict.fromkeys(("playback_url", "fallback_url", "captions_url", "transcript"))
    progress = _own_progress(db, user, item.id) if user else None
    return _public(VideoOut, item, sign_in_required=locked,
                   progress=ProgressOut.model_validate(progress) if progress else None,
                   **(hidden if locked else {}))


@router.get("/learning/{item_id}/progress", response_model=ProgressOut, tags=["learning"])
def get_progress(item_id: uuid.UUID, db: DB, user: CurrentUser):
    get_visible(db, LearningVideo, item_id)
    return _own_progress(db, user, item_id) or ProgressOut()


@router.put("/learning/{item_id}/progress", response_model=ProgressOut, tags=["learning"])
def put_progress(item_id: uuid.UUID, body: ProgressIn, db: DB, user: CurrentUser):
    """Stores the resume position. Percent and completion never go backwards on a rewatch."""
    video = get_visible(db, LearningVideo, item_id)
    now = utcnow()
    position = min(body.position_seconds, video.duration_seconds)
    percent = position * 100 // video.duration_seconds
    done = percent >= get_settings().learning_completion_percent
    row = insert(VideoProgress).values(
        id=uuid.uuid4(), user_id=user.id, video_id=video.id, position_seconds=position,
        percent=percent, completed_at=now if done else None, updated_at=now)
    row = row.on_conflict_do_update(  # atomic, as two devices may report at once
        index_elements=["user_id", "video_id"],
        set_={"position_seconds": position, "updated_at": now,
              "percent": func.greatest(VideoProgress.percent, row.excluded.percent),
              "completed_at": func.coalesce(VideoProgress.completed_at, row.excluded.completed_at)},
    ).returning(VideoProgress)
    out = ProgressOut.model_validate(db.scalars(row).one())
    db.commit()
    return out


@router.get("/me/learning", response_model=list[MyLearningOut], tags=["learning"])
def my_learning(db: DB, user: CurrentUser):
    """The signed-in user's own videos, most recently watched first."""
    rows = db.execute(
        select(LearningVideo, VideoProgress)
        .join(VideoProgress, VideoProgress.video_id == LearningVideo.id)
        .where(VideoProgress.user_id == user.id, visible(LearningVideo, utcnow()))
        .order_by(VideoProgress.updated_at.desc()).limit(100))
    return [MyLearningOut(video=video_summary(v, user), progress=ProgressOut.model_validate(p))
            for v, p in rows]
