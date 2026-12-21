"""Saved news, events and videos (spec 7.2 Saved resources)."""

import uuid

import pytest

from tests.conftest import register
from tests.content_helpers import NEWS, VIDEO, event

TYPES = [("news", "content", NEWS), ("event", "events", event()), ("video", "learning", VIDEO)]


def save(client, type_, id_, h):
    return client.post("/v1/me/saved", json={"item_type": type_, "item_id": id_}, headers=h)


@pytest.mark.parametrize("type_,admin,body", TYPES, ids=[t[0] for t in TYPES])
def test_save_list_and_remove(client, desk, type_, admin, body):
    id_ = desk.publish(admin, body)["id"]
    h = register(client)
    first = save(client, type_, id_, h)
    assert first.status_code == 201
    assert save(client, type_, id_, h).json()["id"] == first.json()["id"]  # saving twice is harmless
    items = client.get("/v1/me/saved", headers=h).json()["items"]
    assert [(i["item_type"], i["available"], i["item"]["title"]) for i in items] == [(type_, True, body["title"])]
    assert client.delete(f"/v1/me/saved/{first.json()['id']}", headers=h).status_code == 204
    assert client.get("/v1/me/saved", headers=h).json()["items"] == []


def test_saved_items_are_private(client, desk):
    id_ = desk.publish("content", NEWS)["id"]
    a, b = register(client, "a@example.com"), register(client, "b@example.com")
    saved = save(client, "news", id_, a).json()["id"]
    assert client.get("/v1/me/saved", headers=b).json()["items"] == []
    assert client.delete(f"/v1/me/saved/{saved}", headers=b).status_code == 404
    assert len(client.get("/v1/me/saved", headers=a).json()["items"]) == 1
    assert client.get("/v1/me/saved").status_code == 401


def test_cannot_save_what_is_not_public(client, desk):
    h = register(client)
    draft = desk.create("content", NEWS)["id"]
    assert save(client, "news", draft, h).status_code == 404
    assert save(client, "news", str(uuid.uuid4()), h).status_code == 404
    assert save(client, "event", desk.publish("learning", VIDEO)["id"], h).status_code == 404


def test_unpublished_saved_item_is_shown_as_unavailable(client, desk):
    id_ = desk.publish("content", NEWS)["id"]
    h = register(client)
    save(client, "news", id_, h)
    desk.unpublish("content", id_)
    r = client.get("/v1/me/saved", headers=h)
    assert r.json()["items"][0]["available"] is False and r.json()["items"][0]["item"] is None
    assert NEWS["title"] not in r.text


def test_filter_and_paging(client, desk):
    h = register(client)
    news = [desk.publish("content", NEWS | {"source_url": f"https://n.example.com/{n}"})["id"] for n in range(3)]
    for n in news:
        save(client, "news", n, h)
    ev = desk.publish("events", event())["id"]
    save(client, "event", ev, h)
    only = client.get("/v1/me/saved", params={"type": "event"}, headers=h).json()["items"]
    assert [i["item_id"] for i in only] == [ev]
    page = client.get("/v1/me/saved", params={"limit": 3}, headers=h).json()
    rest = client.get("/v1/me/saved", params={"limit": 3, "cursor": page["next_cursor"]}, headers=h).json()
    assert [i["item_id"] for i in page["items"] + rest["items"]] == [ev, *news[::-1]]
