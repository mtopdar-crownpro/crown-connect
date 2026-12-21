"""Draft, review, publish, correct and unpublish for all published content (spec 4.3).

Rules kept here so that no route can bypass them:
- nothing becomes public, first version or correction, without an approval;
- the approver must not have written or submitted that version (SEC-07);
- unpublishing is immediate, and putting the item back needs a new approval.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ValidationError
from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError
from app.models.common import utcnow
from app.models.content import (
    ContentItem,
    CorrectionStatus,
    EditorialStatus,
    Event,
    LearningVideo,
    LicenceBasis,
)
from app.models.identity import User
from app.schemas import content as s

_TRACKING_PARAMS = {"fbclid", "gclid", "igshid", "mc_cid", "mc_eid"}


def visible(model: Any, now: datetime) -> ColumnElement[bool]:
    """The single definition of "public": approved, due and not expired. Computed at read time,
    so scheduled publishing and expiry never depend on a background job having run."""
    return and_(model.status == EditorialStatus.published, model.published_at <= now,
                or_(model.expires_at.is_(None), model.expires_at > now))


def source_key(url: str | None) -> str | None:
    """Same article, same key: ignores scheme, www, tracking parameters, fragment, trailing /."""
    if not url:
        return None
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    port = f":{parts.port}" if parts.port not in (None, 80, 443) else ""
    query = sorted((k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                   if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS)
    return f"{host}{port}{parts.path.rstrip('/')}" + (f"?{urlencode(query)}" if query else "")


# --- What each kind needs before review, and what it derives when written or approved ---

def _news_missing(v: s.NewsIn) -> list[str]:
    need = ["summary", "author_name", "licence_basis", "licence_note"]
    need.append("body" if v.licence_basis == LicenceBasis.original else "source_url")
    if v.image_url:
        need.append("image_rights")
    return need + (["sponsor_name"] if v.is_sponsored else [])


def _event_missing(v: s.EventIn) -> list[str]:
    need = ["summary", "organiser_name", "venue", "city", "official_url"]
    if not v.dates_tbc:
        need += ["starts_at", "ends_at"]
    return need + (["sponsor_name"] if v.is_sponsored else [])


def _video_missing(v: s.VideoIn) -> list[str]:
    need = ["description", "author_name", "duration_seconds", "licence_basis", "licence_note",
            "playback_url"]
    return need + ([] if v.captions_url or v.captions_exemption else ["transcript"])


def _check_duplicate(db: Session, values: s.NewsIn, item: ContentItem | None) -> None:
    key = source_key(values.source_url)
    if key is None:
        return
    q = select(ContentItem.id).where(ContentItem.source_url_key == key)
    if item is not None:
        q = q.where(ContentItem.id != item.id)
    if existing := db.scalar(q):
        raise ApiError(409, "DUPLICATE_SOURCE", "This source link is already in use",
                       {"existing_id": str(existing)})


def _news_written(item: ContentItem) -> None:
    item.source_url_key = source_key(item.source_url)


def _event_written(item: Event) -> None:
    zone = ZoneInfo(item.timezone)
    item.starts_on = item.starts_at.astimezone(zone).date() if item.starts_at else None
    item.ends_on = item.ends_at.astimezone(zone).date() if item.ends_at else None


def _event_approved(item: Event, was_seen: bool) -> None:
    """Keep the dates people already saw, so a postponed event can show old and new."""
    new, old = (item.starts_at, item.ends_at), (item.public_starts_at, item.public_ends_at)
    if was_seen and old != (None, None) and new != old:
        item.previous_starts_at, item.previous_ends_at = old
    elif not was_seen or new == (item.previous_starts_at, item.previous_ends_at):
        item.previous_starts_at = item.previous_ends_at = None
    if new != (None, None):
        item.public_starts_at, item.public_ends_at = new


@dataclass(frozen=True)
class Kind:
    path: str
    entity: str
    model: Any
    schema: type[s.EditorialIn]
    update_schema: type[BaseModel]
    out: type[BaseModel]
    missing: Callable[[Any], list[str]]
    check: Callable[[Session, Any, Any], None] = field(default=lambda db, values, item: None)
    on_write: Callable[[Any], None] = field(default=lambda item: None)
    on_approve: Callable[[Any, bool], None] = field(default=lambda item, was_seen: None)

    def values(self, item: Any) -> dict:
        return self.schema.model_validate(item, from_attributes=True).model_dump(mode="json")

    def validate(self, data: dict) -> Any:
        try:
            return self.schema.model_validate(data)
        except ValidationError as exc:
            raise _invalid([(".".join(map(str, e["loc"])), e["msg"]) for e in exc.errors()]) from exc


NEWS = Kind("content", "content", ContentItem, s.NewsIn, s.NewsUpdate, s.NewsAdminOut,
            _news_missing, check=_check_duplicate, on_write=_news_written)
EVENTS = Kind("events", "event", Event, s.EventIn, s.EventUpdate, s.EventAdminOut,
              _event_missing, on_write=_event_written, on_approve=_event_approved)
LEARNING = Kind("learning", "learning_video", LearningVideo, s.VideoIn, s.VideoUpdate,
                s.VideoAdminOut, _video_missing)
KINDS = (NEWS, EVENTS, LEARNING)


# --- Transitions. Each returns the audit detail; the caller commits. ---

def _invalid(problems: list[tuple[str, str]], code: str = "VALIDATION_FAILED",
             message: str = "Request validation failed") -> ApiError:
    return ApiError(422, code, message, [{"field": f, "message": m} for f, m in problems])


def _state_error(message: str) -> ApiError:
    return ApiError(409, "INVALID_STATE", message)


def _diff(old: dict, new: dict) -> dict:
    return {k: {"from": old[k], "to": v} for k, v in new.items() if old[k] != v}


def _write(db: Session, kind: Kind, item: Any, values: Any) -> None:
    for name in type(values).model_fields:
        setattr(item, name, getattr(values, name))
    kind.on_write(item)
    try:
        db.flush()
    except IntegrityError as exc:  # two editors used the same source link at the same moment
        db.rollback()
        if "source_url_key" not in str(exc.orig):
            raise
        raise ApiError(409, "DUPLICATE_SOURCE", "This source link is already in use") from exc


def _contribute(item: Any, user: User) -> None:
    item.contributor_ids = sorted({*(item.contributor_ids or []), str(user.id)})


def get(db: Session, kind: Kind, id_: Any, *, lock: bool = False) -> Any:
    stmt = select(kind.model).where(kind.model.id == id_)
    item = db.scalar(stmt.with_for_update() if lock else stmt)
    if item is None:
        raise ApiError(404, "NOT_FOUND", "Item not found")
    return item


def load(db: Session, kind: Kind, id_: Any, version: int | None = None) -> Any:
    """Load and lock one item, refusing a caller who has not seen its latest version."""
    item = get(db, kind, id_, lock=True)
    if version is not None and version != item.version:
        raise ApiError(409, "VERSION_CONFLICT", "This item was changed by someone else; reload it",
                       {"current_version": item.version})
    return item


def create(db: Session, kind: Kind, values: Any, user: User) -> Any:
    kind.check(db, values, None)
    item = kind.model(created_by=user.id, contributor_ids=[str(user.id)])
    db.add(item)
    _write(db, kind, item, values)
    return item


def edit(db: Session, kind: Kind, item: Any, changes: dict, user: User) -> dict:
    current = kind.values(item)
    before = current | (item.pending_changes or {})
    values = kind.validate(before | changes)
    kind.check(db, values, item)
    after = values.model_dump(mode="json")
    if item.status == EditorialStatus.published:
        if item.published_at <= utcnow() and after["publish_at"] != current["publish_at"]:
            raise _invalid([("publish_at", "This item is already public")])
        # The note belongs to this correction, so keep it even if it repeats the last one.
        noted = "correction_note" in changes or "correction_note" in (item.pending_changes or {})
        item.pending_changes = {
            k: v for k, v in after.items()
            if v != current[k] or (k == "correction_note" and noted)
        } or None
        item.correction_status = CorrectionStatus.draft if item.pending_changes else None
    else:
        _write(db, kind, item, values)
        if item.status == EditorialStatus.in_review:
            item.status = EditorialStatus.draft
    _contribute(item, user)
    item.version += 1
    return {"changes": _diff(before, after)}


def submit(kind: Kind, item: Any, user: User) -> dict:
    correcting = item.status == EditorialStatus.published
    pending = item.pending_changes or {}
    if correcting and not set(pending) - {"correction_note"}:
        raise _state_error("There is no correction to submit")
    if (item.correction_status == CorrectionStatus.in_review
            or item.status == EditorialStatus.in_review):
        raise _state_error("This item is already in review")
    values = kind.validate(kind.values(item) | pending)
    missing = [f for f in kind.missing(values) if getattr(values, f) is None]
    if correcting and not pending.get("correction_note"):
        missing.append("correction_note")
    if missing:
        raise _invalid([(f, "Required before review") for f in missing], "NOT_READY_FOR_REVIEW",
                       "Complete these fields before review")
    if correcting:
        item.correction_status = CorrectionStatus.in_review
    else:
        item.status = EditorialStatus.in_review
    _contribute(item, user)
    item.version += 1
    return {}


def review(db: Session, kind: Kind, item: Any, body: s.ReviewIn, user: User) -> dict:
    correcting = item.correction_status == CorrectionStatus.in_review
    if not correcting and item.status != EditorialStatus.in_review:
        raise _state_error("This item is not waiting for review")
    own_work = str(user.id) in item.contributor_ids
    if own_work and not get_settings().allow_self_review:
        raise ApiError(403, "SELF_REVIEW", "Someone else must review your own work")
    detail: dict = {"changes": {}, "reason": body.reason, "self_review": own_work}
    item.version += 1
    item.review_note = body.reason
    if body.decision == "reject":
        if correcting:
            item.correction_status = CorrectionStatus.draft
        else:
            item.status = EditorialStatus.draft
        return detail

    now = utcnow()
    was_seen = item.published_at is not None and item.published_at <= now
    if correcting:
        current = kind.values(item)
        values = kind.validate(current | item.pending_changes)
        kind.check(db, values, item)
        detail["changes"] = _diff(current, values.model_dump(mode="json"))
        item.pending_changes = item.correction_status = None
        _write(db, kind, item, values)
    if was_seen:
        item.corrected_at = now
    else:
        item.correction_note = None  # nobody saw the earlier version
    if not (correcting and was_seen):
        if item.publish_at and item.publish_at > now:
            item.published_at = item.publish_at
        elif not was_seen:
            item.published_at = now
    kind.on_approve(item, was_seen)
    item.status = EditorialStatus.published
    item.revision += 1
    item.contributor_ids = []
    item.verified_by, item.verified_at = user.id, now
    return detail | {"revision": item.revision, "source_verified": True, "rights_verified": True}


def unpublish(db: Session, kind: Kind, item: Any, reason: str) -> dict:
    if item.status != EditorialStatus.published:
        raise _state_error("Only a published item can be unpublished")
    detail: dict = {"reason": reason, "changes": {}}
    if item.pending_changes:  # keep unfinished work in the copy that is now offline
        current = kind.values(item)
        values = kind.validate(current | item.pending_changes)
        detail["changes"] = _diff(current, values.model_dump(mode="json"))
        item.pending_changes = item.correction_status = None
        _write(db, kind, item, values)
    item.status = EditorialStatus.unpublished
    item.version += 1
    return detail
