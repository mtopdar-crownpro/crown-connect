"""Editorial workflow shared by news, events and learning videos (spec 4.3, TC-03, SEC-07)."""

import pytest

from app.core.config import get_settings
from app.models.identity import PlatformRole
from tests.conftest import register
from tests.content_helpers import NEWS, VIDEO, event, iso, staff

KINDS = [("content", "content", NEWS), ("events", "events", event()), ("learning", "learning", VIDEO)]
each_kind = pytest.mark.parametrize("admin,public,body", KINDS, ids=["news", "events", "learning"])


def public_ids(client, path, **params):
    r = client.get(f"/v1/{path}", params=params)
    assert r.status_code == 200, r.text
    return [i["id"] for i in r.json()["items"]]


def code(r):
    return r.json()["error"]["code"]


@each_kind
def test_not_public_until_approved(client, desk, admin, public, body):
    id_ = desk.create(admin, body)["id"]
    for step in (lambda: None, lambda: desk.submit(admin, id_)):
        step()
        assert public_ids(client, public) == []
        for h in ({}, desk.editor):  # staff see drafts only through the admin routes
            assert client.get(f"/v1/{public}/{id_}", headers=h).status_code == 404
    assert desk.review(admin, id_).status_code == 200
    assert public_ids(client, public) == [id_]
    assert client.get(f"/v1/{public}/{id_}").status_code == 200


@each_kind
def test_public_output_hides_internal_fields(client, desk, admin, public, body):
    id_ = desk.publish(admin, body)["id"]
    out = client.get(f"/v1/{public}/{id_}").json()
    assert not {"licence_note", "pending_changes", "verified_by", "contributor_ids", "review_note",
                "status"} & set(out)


@each_kind
def test_expired_item_hidden(client, desk, admin, public, body):
    id_ = desk.publish(admin, body | {"expires_at": iso(seconds=-1)})["id"]
    assert public_ids(client, public) == []
    assert client.get(f"/v1/{public}/{id_}").status_code == 404


@each_kind
def test_scheduled_item_hidden_until_due(client, db, desk, admin, public, body):
    item = desk.publish(admin, body | {"publish_at": iso(days=1)})
    assert public_ids(client, public) == []
    assert client.get(f"/v1/{public}/{item['id']}").status_code == 404
    from app.api.editorial import KINDS_BY_PATH
    from app.models.common import utcnow
    db.get(KINDS_BY_PATH[admin].model, item["id"]).published_at = utcnow()
    db.commit()
    assert public_ids(client, public) == [item["id"]]


@each_kind
def test_unpublish_hides_and_republish_needs_review(client, desk, admin, public, body):
    id_ = desk.publish(admin, body)["id"]
    r = desk.unpublish(admin, id_)
    assert r.status_code == 200 and r.json()["status"] == "unpublished"
    assert public_ids(client, public) == []
    assert client.get(f"/v1/{public}/{id_}").status_code == 404
    desk.submit(admin, id_)
    assert public_ids(client, public) == []
    assert desk.review(admin, id_).status_code == 200
    assert public_ids(client, public) == [id_]
    actions = [h["action"].split(".")[-1] for h in desk.history(admin, id_)]
    assert actions == ["create", "submit", "approve", "unpublish", "submit", "approve"]
    assert desk.history(admin, id_)[3]["detail"]["reason"] == "Rights withdrawn"


@each_kind
def test_correction_stays_pending_until_approved(client, desk, admin, public, body):
    first = desk.publish(admin, body)
    id_ = first["id"]
    before = client.get(f"/v1/{public}/{id_}").json()
    r = desk.edit(admin, id_, title="Corrected title", correction_note="Fixed the title")
    assert r.json()["pending_changes"]["title"] == "Corrected title"
    assert client.get(f"/v1/{public}/{id_}").json() == before
    desk.approve(admin, id_)
    after = client.get(f"/v1/{public}/{id_}").json()
    assert after["title"] == "Corrected title" and after["correction_note"] == "Fixed the title"
    assert after["published_at"] == before["published_at"]
    assert after["updated_at"] > before["updated_at"]
    assert after["revision"] == before["revision"] + 1
    changed = [h["detail"]["changes"] for h in desk.history(admin, id_) if h["action"].endswith("approve")]
    assert changed[-1]["title"] == {"from": body["title"], "to": "Corrected title"}


def test_rejected_correction_leaves_live_version(client, desk):
    id_ = desk.publish("content", NEWS)["id"]
    desk.edit("content", id_, title="Wrong", correction_note="x")
    desk.submit("content", id_)
    r = desk.review("content", id_, decision="reject", reason="Not supported by the source")
    assert r.json()["status"] == "published" and r.json()["correction_status"] == "draft"
    assert r.json()["review_note"] == "Not supported by the source"
    assert client.get(f"/v1/content/{id_}").json()["title"] == NEWS["title"]


def test_correction_needs_a_note(desk):
    id_ = desk.publish("content", NEWS)["id"]
    desk.edit("content", id_, title="New")
    r = desk.submit("content", id_)
    assert r.status_code == 422 and code(r) == "NOT_READY_FOR_REVIEW"


def test_unpublish_keeps_pending_correction_in_the_offline_copy(client, desk):
    id_ = desk.publish("content", NEWS)["id"]
    desk.edit("content", id_, title="Better", correction_note="Clearer")
    r = desk.unpublish("content", id_).json()
    assert r["title"] == "Better" and r["pending_changes"] is None
    # The editor who wrote the folded-in correction still cannot approve it.
    desk.submit("content", id_)
    assert desk.review("content", id_, headers=desk.editor).status_code == 403


def test_rejection_returns_to_draft_and_needs_reason(desk):
    id_ = desk.create("content", NEWS)["id"]
    desk.submit("content", id_)
    assert desk.review("content", id_, decision="reject").status_code == 422
    r = desk.review("content", id_, decision="reject", reason="No source")
    assert r.json()["status"] == "draft" and r.json()["review_note"] == "No source"


def test_approval_requires_source_and_rights_checks(desk):
    id_ = desk.create("content", NEWS)["id"]
    desk.submit("content", id_)
    for flag in ("source_verified", "rights_verified"):
        assert desk.review("content", id_, **{flag: False}).status_code == 422
    assert desk.review("content", id_).json()["verified_at"]


def test_cannot_review_own_work(client, db, desk):
    id_ = desk.create("content", NEWS)["id"]
    desk.submit("content", id_)
    r = desk.review("content", id_, headers=desk.editor)
    assert r.status_code == 403 and code(r) == "SELF_REVIEW"
    # Editing someone else's draft makes you a contributor too, admin included.
    admin = staff(client, db, "admin@example.com", PlatformRole.admin)
    assert desk.edit("content", id_, headers=admin, title="Edited").status_code == 200
    desk.submit("content", id_)
    assert desk.review("content", id_, headers=admin).status_code == 403


def test_self_review_can_be_allowed_for_a_one_person_team(desk, monkeypatch):
    monkeypatch.setattr(get_settings(), "allow_self_review", True)
    id_ = desk.create("content", NEWS)["id"]
    desk.submit("content", id_)
    assert desk.review("content", id_, headers=desk.editor).status_code == 200
    assert desk.history("content", id_)[-1]["detail"]["self_review"] is True


def test_draft_cannot_skip_review(desk):
    id_ = desk.create("content", NEWS)["id"]
    r = desk.review("content", id_)
    assert r.status_code == 409 and code(r) == "INVALID_STATE"


def test_editing_an_item_in_review_returns_it_to_draft(desk):
    id_ = desk.create("content", NEWS)["id"]
    desk.submit("content", id_)
    assert desk.edit("content", id_, title="Changed").json()["status"] == "draft"


def test_stale_version_is_refused(client, desk):
    item = desk.create("content", NEWS)
    desk.edit("content", item["id"], title="Newer")
    r = client.patch(f"/v1/admin/content/{item['id']}", headers=desk.editor,
                     json={"version": item["version"], "title": "Older"})
    assert r.status_code == 409 and code(r) == "VERSION_CONFLICT"
    desk.submit("content", item["id"])
    r = desk.review("content", item["id"], version=item["version"])
    assert r.status_code == 409 and code(r) == "VERSION_CONFLICT"


def test_live_item_cannot_be_rescheduled(desk):
    id_ = desk.publish("content", NEWS)["id"]
    r = desk.edit("content", id_, publish_at=iso(days=3))
    assert r.status_code == 422


def test_scheduled_item_can_be_rescheduled(client, desk):
    id_ = desk.publish("content", NEWS | {"publish_at": iso(days=1)})["id"]
    later = iso(days=3)
    item = desk.correct("content", id_, publish_at=later, correction_note="Moved")
    assert item["published_at"][:19] == later[:19]
    desk.correct("content", id_, publish_at=None, correction_note="Now")
    assert public_ids(client, "content") == [id_]


@each_kind
def test_admin_routes_need_a_staff_role(client, desk, admin, public, body):
    id_ = desk.create(admin, body)["id"]
    member = register(client, "member@example.com")
    calls = [("GET", ""), ("POST", ""), ("GET", f"/{id_}"), ("PATCH", f"/{id_}"), ("POST", f"/{id_}/submit"),
             ("POST", f"/{id_}/review"), ("POST", f"/{id_}/unpublish"), ("GET", f"/{id_}/history")]
    for method, path in calls:
        assert client.request(method, f"/v1/admin/{admin}{path}", json={}).status_code == 401
        assert client.request(method, f"/v1/admin/{admin}{path}", json={}, headers=member).status_code == 403


def test_admin_list_filters_by_status_including_pending_corrections(client, desk):
    live = desk.publish("content", NEWS)["id"]
    draft = desk.create("content", NEWS | {"source_url": "https://news.example.com/2"})["id"]
    desk.edit("content", live, title="Fix", correction_note="n")
    desk.submit("content", live)

    def ids(**p):
        r = client.get("/v1/admin/content", params=p, headers=desk.editor)
        return {i["id"] for i in r.json()["items"]}
    assert ids() == {live, draft}
    assert ids(status="draft") == {draft}
    assert ids(awaiting_review=True) == {live}


def test_unknown_fields_and_unsafe_links_rejected(client, desk):
    for bad in ({"status": "published"}, {"source_url": "javascript:alert(1)"},
                {"source_url": "https://user:pw@example.com/"}, {"expires_at": "2027-01-01T00:00:00"},
                {"licence_basis": "copied"}):
        assert client.post("/v1/admin/content", json=NEWS | bad, headers=desk.editor).status_code == 422
