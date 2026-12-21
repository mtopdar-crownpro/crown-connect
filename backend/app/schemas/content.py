import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Generic, Literal, TypeVar
from zoneinfo import available_timezones

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    TypeAdapter,
    create_model,
    model_validator,
)

from app.models.content import (
    CorrectionStatus,
    EditorialStatus,
    EventCategory,
    EventStatus,
    LearningCategory,
    LicenceBasis,
    NewsTopic,
    PlaybackKind,
    SavedType,
)

_http_url = TypeAdapter(HttpUrl)


def _check_url(value: str) -> str:
    url = _http_url.validate_python(value)
    if url.username or url.password:
        raise ValueError("Links must not contain sign-in details")
    return value


def _check_timezone(value: str) -> str:
    if value not in available_timezones():
        raise ValueError("Unknown timezone; use an IANA name such as Asia/Kolkata")
    return value


Url = Annotated[str, Field(max_length=1000), AfterValidator(_check_url)]
UtcDatetime = Annotated[AwareDatetime, AfterValidator(lambda d: d.astimezone(UTC))]
Language = Annotated[str, Field(pattern="^(en|hi|bn)$")]


def text(max_length: int):
    return Annotated[str, Field(min_length=1, max_length=max_length)]


class EditorialIn(BaseModel):
    """Fields an editor may set. Only the basics are needed for a draft; the rest is checked
    when it is submitted for review."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    title: text(200)
    language: Language
    publish_at: UtcDatetime | None = None
    expires_at: UtcDatetime | None = None
    correction_note: text(500) | None = None


class NewsIn(EditorialIn):
    topic: NewsTopic
    summary: text(1000) | None = None
    body: text(50000) | None = Field(default=None, description="Plain text or Markdown, not HTML")
    author_name: text(120) | None = None
    source_name: text(160) | None = None
    source_url: Url | None = None
    licence_basis: LicenceBasis | None = None
    licence_note: text(1000) | None = Field(default=None, description="Rights evidence; internal")
    image_url: Url | None = None
    image_credit: text(200) | None = None
    image_rights: text(500) | None = Field(default=None, description="Rights evidence; internal")
    is_sponsored: bool = False
    sponsor_name: text(160) | None = None


class EventIn(EditorialIn):
    category: EventCategory
    summary: text(2000) | None = None
    organiser_name: text(160) | None = None
    organiser_contact: text(200) | None = Field(
        default=None, description="Business contact, shown publicly")
    venue: text(200) | None = None
    city: text(80) | None = None
    country: str = Field(default="IN", pattern="^[A-Z]{2}$")
    timezone: Annotated[str, Field(max_length=40), AfterValidator(_check_timezone)] = "Asia/Kolkata"
    dates_tbc: bool = False
    starts_at: UtcDatetime | None = None
    ends_at: UtcDatetime | None = None
    event_status: EventStatus = EventStatus.scheduled
    official_url: Url | None = None
    registration_url: Url | None = None
    is_sponsored: bool = False
    sponsor_name: text(160) | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.dates_tbc and (self.starts_at or self.ends_at):
            raise ValueError("Leave the dates empty while they are to be confirmed")
        if self.starts_at and self.ends_at and self.ends_at < self.starts_at:
            raise ValueError("The event cannot end before it starts")
        return self


class VideoIn(EditorialIn):
    category: LearningCategory
    description: text(2000) | None = None
    author_name: text(120) | None = None
    duration_seconds: int | None = Field(default=None, ge=1, le=86400)
    playlist: text(120) | None = None
    playlist_position: int | None = Field(default=None, ge=1, le=10000)
    licence_basis: LicenceBasis | None = None
    licence_note: text(1000) | None = Field(default=None, description="Rights evidence; internal")
    playback_url: Url | None = None
    playback_kind: PlaybackKind = PlaybackKind.file
    fallback_url: Url | None = Field(
        default=None, description="Link offered to the user when the video will not play")
    thumbnail_url: Url | None = None
    captions_url: Url | None = None
    transcript: text(100000) | None = None
    captions_exemption: text(300) | None = Field(
        default=None, description="Why captions or a transcript are not feasible")
    guest_access: bool = Field(
        default=False, description="Only when the licence allows playing without sign-in")


def _update_schema(name: str, base: type[EditorialIn]) -> type[BaseModel]:
    """Every field optional, plus the version being edited. The merged result is validated
    against the full schema, so the rules are written once."""
    fields: dict[str, Any] = {n: (f.annotation | None, None) for n, f in base.model_fields.items()}
    return create_model(name, __config__=ConfigDict(extra="forbid"), version=(int, ...), **fields)


NewsUpdate = _update_schema("NewsUpdate", NewsIn)
EventUpdate = _update_schema("EventUpdate", EventIn)
VideoUpdate = _update_schema("VideoUpdate", VideoIn)


class ReviewIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    version: int
    source_verified: bool = False
    rights_verified: bool = False
    reason: str | None = Field(default=None, min_length=3, max_length=500)

    @model_validator(mode="after")
    def _complete(self):
        if self.decision == "reject" and not self.reason:
            raise ValueError("Give a reason for the rejection")
        if self.decision == "approve" and not (self.source_verified and self.rights_verified):
            raise ValueError("Confirm that the source and the rights were checked")
        return self


class UnpublishIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=3, max_length=500)


class _Workflow(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    status: EditorialStatus
    pending_changes: dict | None
    correction_status: CorrectionStatus | None
    version: int
    revision: int
    published_at: UtcDatetime | None
    corrected_at: UtcDatetime | None
    review_note: str | None
    created_by: uuid.UUID | None
    verified_by: uuid.UUID | None
    verified_at: UtcDatetime | None
    created_at: UtcDatetime
    updated_at: UtcDatetime


class NewsAdminOut(NewsIn, _Workflow):
    pass


class EventAdminOut(EventIn, _Workflow):
    previous_starts_at: UtcDatetime | None
    previous_ends_at: UtcDatetime | None


class VideoAdminOut(VideoIn, _Workflow):
    pass


class HistoryEntry(BaseModel):
    action: str
    at: UtcDatetime
    actor_id: uuid.UUID | None
    actor_name: str | None
    detail: dict


T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    next_cursor: str | None


class PublicOut(BaseModel):
    """What everyone may see. Internal fields are absent here by design."""

    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    title: str
    language: str
    published_at: UtcDatetime
    updated_at: UtcDatetime
    correction_note: str | None
    revision: int


class NewsSummary(PublicOut):
    topic: NewsTopic
    summary: str
    author_name: str
    source_name: str | None
    source_url: str | None
    licence_basis: LicenceBasis
    image_url: str | None
    image_credit: str | None
    is_sponsored: bool
    sponsor_name: str | None


class NewsOut(NewsSummary):
    body: str | None


class EventOut(PublicOut):
    category: EventCategory
    summary: str
    organiser_name: str
    organiser_contact: str | None
    venue: str
    city: str
    country: str
    timezone: str
    event_status: EventStatus
    dates_tbc: bool
    starts_at: UtcDatetime | None
    ends_at: UtcDatetime | None
    starts_at_local: datetime | None
    ends_at_local: datetime | None
    previous_starts_at: UtcDatetime | None
    previous_ends_at: UtcDatetime | None
    has_ended: bool
    official_url: str
    registration_url: str | None
    verified_at: UtcDatetime
    is_sponsored: bool
    sponsor_name: str | None


class ProgressIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position_seconds: int = Field(ge=0, le=86400)


class ProgressOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    position_seconds: int = 0
    percent: int = 0
    completed_at: UtcDatetime | None = None
    updated_at: UtcDatetime | None = None


class VideoSummary(PublicOut):
    category: LearningCategory
    description: str
    author_name: str
    duration_seconds: int
    playlist: str | None
    playlist_position: int | None
    thumbnail_url: str | None
    sign_in_required: bool


class VideoOut(VideoSummary):
    licence_basis: LicenceBasis
    playback_url: str | None
    playback_kind: PlaybackKind
    fallback_url: str | None
    captions_url: str | None
    transcript: str | None
    progress: ProgressOut | None


class MyLearningOut(BaseModel):
    video: VideoSummary
    progress: ProgressOut


class SaveIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    item_type: SavedType
    item_id: uuid.UUID


class SavedOut(BaseModel):
    id: uuid.UUID
    item_type: SavedType
    item_id: uuid.UUID
    saved_at: UtcDatetime
    available: bool = Field(description="False once the item expired or was unpublished")
    item: NewsSummary | EventOut | VideoSummary | None
