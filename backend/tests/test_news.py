"""FR-06 Jewellery industry news."""

from tests.content_helpers import NEWS
from tests.test_editorial import code, public_ids


def story(n, **kw):
    return NEWS | {"title": f"Story {n}", "source_url": f"https://news.example.com/{n}"} | kw


def test_duplicate_source_url_is_reported_not_silently_added(client, desk):
    first = desk.create("content", NEWS)
    same = "http://www.news.example.com/story-1/?utm_source=x&fbclid=1#top"
    r = client.post("/v1/admin/content", json=NEWS | {"source_url": same}, headers=desk.editor)
    assert r.status_code == 409 and code(r) == "DUPLICATE_SOURCE"
    assert r.json()["error"]["details"]["existing_id"] == first["id"]
    # A meaningful query string is a different article.
    desk.create("content", NEWS | {"source_url": "https://news.example.com/story-1?id=2"})


def test_duplicate_source_url_refused_on_edit_and_correction(client, desk):
    desk.create("content", NEWS)
    other = desk.create("content", story(2))["id"]
    assert code(desk.edit("content", other, source_url=NEWS["source_url"])) == "DUPLICATE_SOURCE"
    desk.approve("content", other)
    assert code(desk.edit("content", other, source_url=NEWS["source_url"])) == "DUPLICATE_SOURCE"


def test_correction_racing_for_a_source_url_is_refused_at_approval(client, desk):
    live = desk.publish("content", story(1))["id"]
    desk.edit("content", live, source_url="https://news.example.com/9", correction_note="n")
    desk.create("content", story(9))
    desk.submit("content", live)
    r = desk.review("content", live)
    assert r.status_code == 409 and code(r) == "DUPLICATE_SOURCE"
    assert client.get(f"/v1/content/{live}").json()["source_url"] == "https://news.example.com/1"


def test_rights_needed_before_review(client, desk):
    cases = [
        ({"licence_basis": None}, "licence_basis"), ({"licence_note": None}, "licence_note"),
        ({"source_url": None}, "source_url"), ({"author_name": None}, "author_name"),
        ({"image_url": "https://img.example.com/a.jpg"}, "image_rights"),
        ({"is_sponsored": True}, "sponsor_name"), ({"summary": None}, "summary"),
    ]
    for n, (change, field) in enumerate(cases):
        id_ = desk.create("content", story(n, **change) | change)["id"]
        r = desk.submit("content", id_)
        assert r.status_code == 422, field
        assert [d["field"] for d in r.json()["error"]["details"]] == [field]


def test_original_article_needs_no_source_link_but_needs_a_body(desk):
    id_ = desk.create("content", NEWS | {"licence_basis": "original", "source_url": None})["id"]
    assert [d["field"] for d in desk.submit("content", id_).json()["error"]["details"]] == ["body"]
    desk.edit("content", id_, body="Our own words")
    assert desk.submit("content", id_).status_code == 200


def test_filters_topic_language_search_and_sponsored(client, desk):
    a = desk.publish("content", story(1, topic="market", title="Gold demand 100%"))["id"]
    b = desk.publish("content", story(2, topic="design", language="hi"))["id"]
    c = desk.publish("content", story(3, is_sponsored=True, sponsor_name="Sample Sponsor"))["id"]
    assert public_ids(client, "content") == [c, b, a]
    assert public_ids(client, "content", type="news", topic="design") == [b]
    assert public_ids(client, "content", language="hi") == [b]
    assert public_ids(client, "content", q="gold DEMAND") == [a]
    assert public_ids(client, "content", q="%") == [a]  # wildcard characters are literal
    assert public_ids(client, "content", sponsored=False) == [b, a]
    sponsored = client.get("/v1/content", params={"sponsored": True}).json()["items"]
    assert [(i["id"], i["sponsor_name"]) for i in sponsored] == [(c, "Sample Sponsor")]
    assert client.get("/v1/content", params={"topic": "nope"}).status_code == 422


def test_cursor_pages_cover_every_story_once(client, desk):
    ids = [desk.publish("content", story(n))["id"] for n in range(5)]
    seen, cursor = [], None
    for _ in range(3):
        page = client.get("/v1/content", params={"limit": 2} | ({"cursor": cursor} if cursor else {})).json()
        seen += [i["id"] for i in page["items"]]
        cursor = page["next_cursor"]
    assert seen == ids[::-1] and cursor is None
    assert client.get("/v1/content", params={"cursor": "junk"}).status_code == 422
    assert client.get("/v1/content", params={"limit": 101}).status_code == 422
