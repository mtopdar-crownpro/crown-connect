"""Content service entities: news (FR-06), events (FR-07), learning videos (FR-14), saved items."""

import enum
import uuid
from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base
from app.models.common import IdMixin, TimestampMixin, utcnow


class EditorialStatus(str, enum.Enum):
    draft = "draft"
    in_review = "in_review"
    published = "published"
    unpublished = "unpublished"


class CorrectionStatus(str, enum.Enum):
    draft = "draft"
    in_review = "in_review"


class LicenceBasis(str, enum.Enum):
    original = "original"
    licensed = "licensed"
    link_out = "link_out"


class NewsTopic(str, enum.Enum):
    market = "market"
    design = "design"
    technology = "technology"
    regulation = "regulation"
    trade = "trade"
    business = "business"


class EventCategory(str, enum.Enum):
    exhibition = "exhibition"
    trade_fair = "trade_fair"
    conference = "conference"
    workshop = "workshop"


class EventStatus(str, enum.Enum):
    scheduled = "scheduled"
    postponed = "postponed"
    cancelled = "cancelled"


class LearningCategory(str, enum.Enum):
    purity = "purity"
    pricing = "pricing"
    craft = "craft"
    retail = "retail"
    compliance = "compliance"
    software = "software"


class PlaybackKind(str, enum.Enum):
    file = "file"
    hls = "hls"
    embed = "embed"


class SavedType(str, enum.Enum):
    news = "news"
    event = "event"
    video = "video"


def _enum(cls: type[enum.Enum]) -> Enum:
    # Stored as text so that adding a topic or category later needs no database type change.
    return Enum(cls, native_enum=False, length=20)


class EditorialMixin(IdMixin, TimestampMixin):
    """Draft, review, publish and correction state shared by every kind of published content."""

    title: Mapped[str] = mapped_column(String(200))
    language: Mapped[str] = mapped_column(String(8), index=True)

    status: Mapped[EditorialStatus] = mapped_column(
        _enum(EditorialStatus), default=EditorialStatus.draft, index=True
    )
    # Corrections to a published item wait here, so the approved version stays live meanwhile.
    pending_changes: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    correction_status: Mapped[CorrectionStatus | None] = mapped_column(_enum(CorrectionStatus))
    version: Mapped[int] = mapped_column(Integer, default=1)  # every change; optimistic locking
    revision: Mapped[int] = mapped_column(Integer, default=0)  # approved public versions

    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # requested
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    corrected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    correction_note: Mapped[str | None] = mapped_column(String(500))

    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    # Everyone who wrote or submitted the version now awaiting approval; none may approve it.
    contributor_ids: Mapped[list] = mapped_column(JSON, default=list)
    review_note: Mapped[str | None] = mapped_column(String(500))
    verified_by: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ContentItem(EditorialMixin, Base):
    __tablename__ = "content_items"

    type: Mapped[str] = mapped_column(String(20), default="news")
    topic: Mapped[NewsTopic] = mapped_column(_enum(NewsTopic), index=True)
    summary: Mapped[str | None] = mapped_column(String(1000))
    body: Mapped[str | None] = mapped_column(Text)
    author_name: Mapped[str | None] = mapped_column(String(120))
    source_name: Mapped[str | None] = mapped_column(String(160))
    source_url: Mapped[str | None] = mapped_column(String(1000))
    source_url_key: Mapped[str | None] = mapped_column(String(1000), unique=True)
    licence_basis: Mapped[LicenceBasis | None] = mapped_column(_enum(LicenceBasis))
    licence_note: Mapped[str | None] = mapped_column(String(1000))
    image_url: Mapped[str | None] = mapped_column(String(1000))
    image_credit: Mapped[str | None] = mapped_column(String(200))
    image_rights: Mapped[str | None] = mapped_column(String(500))
    is_sponsored: Mapped[bool] = mapped_column(Boolean, default=False)
    sponsor_name: Mapped[str | None] = mapped_column(String(160))


class Event(EditorialMixin, Base):
    __tablename__ = "events"

    category: Mapped[EventCategory] = mapped_column(_enum(EventCategory), index=True)
    summary: Mapped[str | None] = mapped_column(String(2000))
    organiser_name: Mapped[str | None] = mapped_column(String(160))
    organiser_contact: Mapped[str | None] = mapped_column(String(200))
    venue: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(80), index=True)
    country: Mapped[str] = mapped_column(String(2), default="IN")
    timezone: Mapped[str] = mapped_column(String(40), default="Asia/Kolkata")
    dates_tbc: Mapped[bool] = mapped_column(Boolean, default=False)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Calendar days in the event's own timezone, for date filters.
    starts_on: Mapped[date | None] = mapped_column(Date)
    ends_on: Mapped[date | None] = mapped_column(Date)
    # Last dates shown to the public, and the ones they replaced.
    public_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    public_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    previous_ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    event_status: Mapped[EventStatus] = mapped_column(
        _enum(EventStatus), default=EventStatus.scheduled
    )
    official_url: Mapped[str | None] = mapped_column(String(1000))
    registration_url: Mapped[str | None] = mapped_column(String(1000))
    is_sponsored: Mapped[bool] = mapped_column(Boolean, default=False)
    sponsor_name: Mapped[str | None] = mapped_column(String(160))


class LearningVideo(EditorialMixin, Base):
    __tablename__ = "learning_videos"

    category: Mapped[LearningCategory] = mapped_column(_enum(LearningCategory), index=True)
    description: Mapped[str | None] = mapped_column(String(2000))
    author_name: Mapped[str | None] = mapped_column(String(120))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    playlist: Mapped[str | None] = mapped_column(String(120), index=True)
    playlist_position: Mapped[int | None] = mapped_column(Integer)
    licence_basis: Mapped[LicenceBasis | None] = mapped_column(_enum(LicenceBasis))
    licence_note: Mapped[str | None] = mapped_column(String(1000))
    playback_url: Mapped[str | None] = mapped_column(String(1000))
    playback_kind: Mapped[PlaybackKind] = mapped_column(
        _enum(PlaybackKind), default=PlaybackKind.file
    )
    fallback_url: Mapped[str | None] = mapped_column(String(1000))
    thumbnail_url: Mapped[str | None] = mapped_column(String(1000))
    captions_url: Mapped[str | None] = mapped_column(String(1000))
    transcript: Mapped[str | None] = mapped_column(Text)
    captions_exemption: Mapped[str | None] = mapped_column(String(300))
    guest_access: Mapped[bool] = mapped_column(Boolean, default=False)


class VideoProgress(IdMixin, Base):
    __tablename__ = "video_progress"
    __table_args__ = (UniqueConstraint("user_id", "video_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    video_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("learning_videos.id", ondelete="CASCADE"), index=True
    )
    position_seconds: Mapped[int] = mapped_column(Integer)
    percent: Mapped[int] = mapped_column(Integer)  # furthest point reached
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class SavedItem(IdMixin, Base):
    __tablename__ = "saved_items"
    __table_args__ = (UniqueConstraint("user_id", "item_type", "item_id"),)

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    item_type: Mapped[SavedType] = mapped_column(_enum(SavedType))
    item_id: Mapped[uuid.UUID] = mapped_column(Uuid, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
