"""Clearly labelled sample news, events and videos for development and demos.

Everything here is invented. Links use the reserved example.com domain, so sample videos do not
play and clients show the fallback link instead. Each sample has a fixed id: seeding again adds
nothing, and does not bring back a sample that an editor has unpublished or changed.
"""

import uuid
from datetime import timedelta

from sqlalchemy.orm import Session

from app.models.common import utcnow
from app.models.content import EditorialStatus
from app.models.identity import AuditLog
from app.services.editorial import EVENTS, LEARNING, NEWS, Kind

_NAMESPACE = uuid.UUID("5f0a4c1e-6d52-4a53-9f0e-3a1f6f0c7d10")
_RIGHTS = "Synthetic sample written for Crown Connect; no third-party material"


def _news(slug: str, title: str, summary: str, topic: str, **extra) -> dict:
    return {"slug": slug, "title": f"[SAMPLE] {title}", "summary": summary, "topic": topic,
            "language": "en", "author_name": "Crown Connect sample desk",
            "body": f"{summary}\n\nThis is invented sample text, not a real news report.",
            "licence_basis": "original", "licence_note": _RIGHTS} | extra


def _event(slug: str, title: str, city: str, category: str, starts_in_days: int, **extra) -> dict:
    start = (utcnow() + timedelta(days=starts_in_days)).replace(
        hour=4, minute=30, second=0, microsecond=0)
    return {"slug": slug, "title": f"[SAMPLE] {title}", "language": "en", "category": category,
            "summary": "Invented sample event. It is not taking place.",
            "organiser_name": "Sample Organiser", "organiser_contact": "events@example.com",
            "venue": "Sample Exhibition Hall", "city": city, "starts_at": start,
            "ends_at": start + timedelta(days=2, hours=8),
            "official_url": f"https://events.example.com/{slug}",
            "registration_url": f"https://events.example.com/{slug}/register"} | extra


def _video(slug: str, title: str, category: str, minutes: int, **extra) -> dict:
    return {"slug": slug, "title": f"[SAMPLE] {title}", "language": "en", "category": category,
            "description": "Placeholder lesson. The video link does not play.",
            "author_name": "Crown Connect sample trainer", "duration_seconds": minutes * 60,
            "licence_basis": "original", "licence_note": _RIGHTS,
            "playback_url": f"https://video.example.com/{slug}.mp4",
            "fallback_url": f"https://video.example.com/watch/{slug}",
            "transcript": "Placeholder transcript for a sample lesson.", "guest_access": True} | extra


def _samples() -> dict[Kind, list[dict]]:
    return {
        NEWS: [
            _news("hallmark-basics", "How a hallmarking update would appear here",
                  "Shows how a regulation story looks in the feed.", "regulation"),
            _news("design-trends", "Lightweight design ideas for the festive counter",
                  "Shows how a design story looks in the feed.", "design"),
            _news("hindi-market", "बाज़ार समाचार का नमूना",
                  "यह केवल नमूना सामग्री है, वास्तविक समाचार नहीं।", "market", language="hi",
                  body="यह केवल नमूना सामग्री है, वास्तविक समाचार नहीं।"),
            _news("sponsored-post", "How a sponsored post is labelled",
                  "Shows the sponsor label.", "business", is_sponsored=True,
                  sponsor_name="Sample Sponsor"),
        ],
        EVENTS: [
            _event("mumbai-fair", "Mumbai jewellery exhibition", "Mumbai", "exhibition", 30),
            _event("jaipur-workshop", "Gemstone setting workshop", "Jaipur", "workshop", 45),
            _event("kolkata-conference", "Retail jewellers conference", "Kolkata", "conference", 0,
                   dates_tbc=True, starts_at=None, ends_at=None),
        ],
        LEARNING: [
            _video("purity-1", "Understanding gold fineness", "purity", 6,
                   playlist="[SAMPLE] Purity basics", playlist_position=1),
            _video("purity-2", "Reading a hallmark", "purity", 5,
                   playlist="[SAMPLE] Purity basics", playlist_position=2),
            _video("members-pricing", "Explaining making charges", "pricing", 8,
                   guest_access=False),
        ],
    }


def seed_content(db: Session) -> None:
    now = utcnow()
    for kind, samples in _samples().items():
        for sample in samples:
            id_ = uuid.uuid5(_NAMESPACE, f"{kind.path}/{sample.pop('slug')}")
            if db.get(kind.model, id_):
                continue
            values = kind.schema.model_validate(sample)
            item = kind.model(id=id_, status=EditorialStatus.published, revision=1,
                              published_at=now, verified_at=now)
            for name in type(values).model_fields:
                setattr(item, name, getattr(values, name))
            kind.on_write(item)
            kind.on_approve(item, False)
            db.add(item)
            db.add(AuditLog(action=f"{kind.entity}.seed", entity=kind.entity, entity_id=str(id_),
                            detail={"sample": True}))
    db.flush()
