"""Shared set-up for the news, events and learning tests. All content here is synthetic."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.identity import PlatformRole, User
from tests.conftest import register

NEWS = {
    "title": "Sample headline", "summary": "Sample summary", "topic": "market", "language": "en",
    "author_name": "Sample Desk", "licence_basis": "link_out",
    "licence_note": "Internal: permission email 42", "source_name": "Sample Source",
    "source_url": "https://news.example.com/story-1",
}
VIDEO = {
    "title": "Sample lesson", "description": "Sample description", "category": "purity",
    "language": "en", "author_name": "Sample Trainer", "duration_seconds": 600,
    "licence_basis": "original", "licence_note": "Internal: recorded in house",
    "playback_url": "https://video.example.com/lesson.mp4", "playback_kind": "file",
    "fallback_url": "https://video.example.com/watch/lesson", "transcript": "Sample transcript",
    "guest_access": True,
}


def iso(**delta) -> str:
    return (datetime.now(UTC) + timedelta(**delta)).isoformat()


def event(**kw) -> dict:
    return {
        "title": "Sample jewellery fair", "summary": "Sample event", "category": "exhibition",
        "language": "en", "organiser_name": "Sample Organiser", "organiser_contact": "fair@example.com",
        "venue": "Sample Hall", "city": "Mumbai", "country": "IN", "timezone": "Asia/Kolkata",
        "starts_at": iso(days=30), "ends_at": iso(days=32),
        "official_url": "https://fair.example.com", "registration_url": "https://fair.example.com/register",
    } | kw


def staff(client, db, email, role=PlatformRole.editor):
    h = register(client, email)
    db.scalar(select(User).where(User.email == email)).platform_role = role
    db.commit()
    return h


class Desk:
    """An editor and a separate reviewer driving the admin API."""

    def __init__(self, client, db):
        self.client = client
        self.editor = staff(client, db, "editor@example.com")
        self.reviewer = staff(client, db, "reviewer@example.com", PlatformRole.moderator)

    def create(self, kind, body):
        r = self.client.post(f"/v1/admin/{kind}", json=body, headers=self.editor)
        assert r.status_code == 201, r.text
        return r.json()

    def get(self, kind, id_):
        return self.client.get(f"/v1/admin/{kind}/{id_}", headers=self.editor).json()

    def edit(self, kind, id_, headers=None, **changes):
        body = {"version": self.get(kind, id_)["version"]} | changes
        return self.client.patch(f"/v1/admin/{kind}/{id_}", json=body, headers=headers or self.editor)

    def submit(self, kind, id_):
        return self.client.post(f"/v1/admin/{kind}/{id_}/submit", headers=self.editor)

    def review(self, kind, id_, headers=None, **kw):
        body = {"decision": "approve", "version": self.get(kind, id_)["version"],
                "source_verified": True, "rights_verified": True} | kw
        return self.client.post(f"/v1/admin/{kind}/{id_}/review", json=body,
                                headers=headers or self.reviewer)

    def unpublish(self, kind, id_, reason="Rights withdrawn"):
        return self.client.post(f"/v1/admin/{kind}/{id_}/unpublish", json={"reason": reason},
                                headers=self.editor)

    def approve(self, kind, id_):
        r = self.submit(kind, id_)
        assert r.status_code == 200, r.text
        r = self.review(kind, id_)
        assert r.status_code == 200, r.text
        return r.json()

    def publish(self, kind, body):
        return self.approve(kind, self.create(kind, body)["id"])

    def correct(self, kind, id_, **changes):
        r = self.edit(kind, id_, **changes)
        assert r.status_code == 200, r.text
        return self.approve(kind, id_)

    def history(self, kind, id_):
        return self.client.get(f"/v1/admin/{kind}/{id_}/history", headers=self.editor).json()
