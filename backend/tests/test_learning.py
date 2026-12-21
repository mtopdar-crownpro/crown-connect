"""FR-14 Educational videos and per-user progress."""

from tests.conftest import register
from tests.content_helpers import VIDEO
from tests.test_editorial import public_ids


def put(client, id_, seconds, h):
    return client.put(f"/v1/learning/{id_}/progress", json={"position_seconds": seconds}, headers=h)


def test_filters_and_playlist_order(client, desk):
    two = desk.publish("learning", VIDEO | {"playlist": "Basics", "playlist_position": 2})["id"]
    one = desk.publish("learning", VIDEO | {"playlist": "Basics", "playlist_position": 1})["id"]
    hindi = desk.publish("learning", VIDEO | {"language": "hi", "category": "pricing"})["id"]
    assert public_ids(client, "learning") == [hindi, one, two]
    assert public_ids(client, "learning", playlist="Basics") == [one, two]
    assert public_ids(client, "learning", language="hi") == [hindi]
    assert public_ids(client, "learning", category="purity") == [one, two]
    first = client.get("/v1/learning", params={"playlist": "Basics", "limit": 1}).json()
    assert public_ids(client, "learning", playlist="Basics", limit=1, cursor=first["next_cursor"]) == [two]


def test_members_only_video_hides_stream_from_guests(client, desk):
    id_ = desk.publish("learning", VIDEO | {"guest_access": False})["id"]
    for out in (client.get(f"/v1/learning/{id_}").json(), client.get("/v1/learning").json()["items"][0]):
        assert out["sign_in_required"] is True
        assert "video.example.com" not in str(out)
    out = client.get(f"/v1/learning/{id_}", headers=register(client)).json()
    assert out["sign_in_required"] is False and out["playback_url"] == VIDEO["playback_url"]


def test_fallback_link_given_for_broken_video(client, desk):
    id_ = desk.publish("learning", VIDEO)["id"]
    assert client.get(f"/v1/learning/{id_}").json()["fallback_url"] == VIDEO["fallback_url"]


def test_needs_rights_stream_and_captions_before_review(desk):
    id_ = desk.create("learning", VIDEO | {"licence_basis": None, "playback_url": None,
                                           "transcript": None, "duration_seconds": None})["id"]
    fields = {d["field"] for d in desk.submit("learning", id_).json()["error"]["details"]}
    assert fields == {"licence_basis", "playback_url", "duration_seconds", "transcript"}
    desk.edit("learning", id_, licence_basis="original", playback_url=VIDEO["playback_url"],
              duration_seconds=60, captions_exemption="Silent demonstration")
    assert desk.submit("learning", id_).status_code == 200


def test_progress_resumes_on_another_device(client, desk):
    id_ = desk.publish("learning", VIDEO)["id"]
    r = put(client, id_, 150, register(client))
    assert r.status_code == 200 and r.json()["percent"] == 25 and r.json()["completed_at"] is None
    login = client.post("/v1/auth/login", json={"email": "a@example.com", "password": "password123"}).json()
    other_device = {"Authorization": f"Bearer {login['access_token']}"}
    assert client.get(f"/v1/learning/{id_}/progress", headers=other_device).json()["position_seconds"] == 150
    assert client.get(f"/v1/learning/{id_}", headers=other_device).json()["progress"]["position_seconds"] == 150


def test_users_see_only_their_own_progress(client, desk):
    id_ = desk.publish("learning", VIDEO)["id"]
    a, b = register(client, "a@example.com"), register(client, "b@example.com")
    put(client, id_, 300, a)
    assert client.get(f"/v1/learning/{id_}/progress", headers=b).json()["position_seconds"] == 0
    assert client.get(f"/v1/learning/{id_}", headers=b).json()["progress"] is None
    assert client.get("/v1/me/learning", headers=b).json() == []
    put(client, id_, 60, b)
    assert client.get(f"/v1/learning/{id_}/progress", headers=a).json()["position_seconds"] == 300
    mine = client.get("/v1/me/learning", headers=a).json()
    assert [(m["video"]["id"], m["progress"]["percent"]) for m in mine] == [(id_, 50)]


def test_progress_needs_sign_in(client, desk):
    id_ = desk.publish("learning", VIDEO)["id"]
    assert put(client, id_, 1, {}).status_code == 401
    assert client.get(f"/v1/learning/{id_}/progress").status_code == 401
    assert client.get("/v1/me/learning").status_code == 401
    assert client.get(f"/v1/learning/{id_}").json()["progress"] is None


def test_completion_at_threshold_survives_rewatching(client, desk):
    id_ = desk.publish("learning", VIDEO)["id"]
    h = register(client)
    assert put(client, id_, 539, h).json()["completed_at"] is None
    done = put(client, id_, 540, h).json()
    assert done["completed_at"]
    again = put(client, id_, 10, h).json()
    assert again["position_seconds"] == 10 and again["percent"] == 90
    assert again["completed_at"] == done["completed_at"]


def test_position_is_bounded(client, desk):
    id_ = desk.publish("learning", VIDEO)["id"]
    h = register(client)
    out = put(client, id_, 9999, h).json()  # players may report slightly past the end
    assert out["position_seconds"] == 600 and out["percent"] == 100
    assert put(client, id_, -1, h).status_code == 422


def test_unpublished_video_has_no_progress_routes(client, desk):
    h = register(client)
    draft = desk.create("learning", VIDEO)["id"]
    assert put(client, draft, 5, h).status_code == 404
    id_ = desk.publish("learning", VIDEO)["id"]
    put(client, id_, 5, h)
    desk.unpublish("learning", id_)
    assert put(client, id_, 9, h).status_code == 404
    assert client.get(f"/v1/learning/{id_}/progress", headers=h).status_code == 404
    assert client.get("/v1/me/learning", headers=h).json() == []
