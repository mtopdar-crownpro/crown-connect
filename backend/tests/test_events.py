"""FR-07 Exhibition and trade-fair calendar."""

from tests.content_helpers import event, iso
from tests.test_editorial import public_ids


def test_times_are_utc_with_local_time_shown(client, desk):
    id_ = desk.publish("events", event(starts_at="2030-03-10T10:00:00+05:30",
                                       ends_at="2030-03-12T18:00:00+05:30"))["id"]
    out = client.get(f"/v1/events/{id_}").json()
    assert out["starts_at"] == "2030-03-10T04:30:00Z"
    assert out["starts_at_local"] == "2030-03-10T10:00:00+05:30"
    assert out["timezone"] == "Asia/Kolkata"


def test_date_filter_uses_the_events_own_timezone(client, desk):
    # 01:00 to 03:00 on 10 March in India is still 9 March in UTC.
    id_ = desk.publish("events", event(starts_at="2030-03-10T01:00:00+05:30",
                                       ends_at="2030-03-10T03:00:00+05:30"))["id"]
    assert public_ids(client, "events", **{"from": "2030-03-10", "to": "2030-03-10"}) == [id_]
    assert public_ids(client, "events", **{"from": "2030-03-09", "to": "2030-03-09"}) == []
    assert client.get("/v1/events", params={"from": "2030-03-10", "to": "2030-03-01"}).status_code == 422


def test_date_filter_includes_events_already_running(client, desk):
    id_ = desk.publish("events", event(starts_at="2030-03-10T10:00:00Z", ends_at="2030-03-14T10:00:00Z"))["id"]
    assert public_ids(client, "events", **{"from": "2030-03-12", "to": "2030-03-20"}) == [id_]
    assert public_ids(client, "events", **{"from": "2030-03-15"}) == []


def test_filters_and_soonest_first(client, desk):
    late = desk.publish("events", event(city="Jaipur", category="conference", starts_at=iso(days=60),
                                        ends_at=iso(days=61)))["id"]
    soon = desk.publish("events", event())["id"]
    tbc = desk.publish("events", event(title="TBC", dates_tbc=True, starts_at=None, ends_at=None))["id"]
    assert public_ids(client, "events") == [soon, late, tbc]
    assert public_ids(client, "events", city="jaipur") == [late]
    assert public_ids(client, "events", category="exhibition") == [soon, tbc]
    assert public_ids(client, "events", country="AE") == []
    assert public_ids(client, "events", to="2099-01-01") == [soon, late]
    pages = client.get("/v1/events", params={"limit": 2}).json()
    assert public_ids(client, "events", limit=2, cursor=pages["next_cursor"]) == [tbc]


def test_ended_event_is_archived(client, desk):
    id_ = desk.publish("events", event(starts_at=iso(days=-3), ends_at=iso(days=-1)))["id"]
    assert public_ids(client, "events") == []
    assert public_ids(client, "events", include_past=True) == [id_]
    assert client.get(f"/v1/events/{id_}").json()["has_ended"] is True


def test_dates_required_unless_marked_tbc(desk):
    id_ = desk.create("events", event(starts_at=None, ends_at=None))["id"]
    fields = {d["field"] for d in desk.submit("events", id_).json()["error"]["details"]}
    assert fields == {"starts_at", "ends_at"}
    desk.edit("events", id_, dates_tbc=True)
    assert desk.submit("events", id_).status_code == 200


def test_invalid_event_input(client, desk):
    for bad in ({"ends_at": iso(days=1)}, {"timezone": "Mars/Base"}, {"dates_tbc": True},
                {"starts_at": "2030-01-01T10:00:00"}):
        assert client.post("/v1/admin/events", json=event(**bad), headers=desk.editor).status_code == 422
    # The same rules hold when a partial edit is merged with the stored event.
    id_ = desk.create("events", event())["id"]
    assert desk.edit("events", id_, ends_at=iso(days=1)).status_code == 422


def test_official_source_required_before_review(desk):
    id_ = desk.create("events", event(official_url=None))["id"]
    assert [d["field"] for d in desk.submit("events", id_).json()["error"]["details"]] == ["official_url"]


def test_postponed_event_shows_old_and_new_dates(client, desk):
    id_ = desk.publish("events", event(starts_at="2030-03-10T04:30:00Z", ends_at="2030-03-12T04:30:00Z"))["id"]
    desk.correct("events", id_, event_status="postponed", starts_at="2030-05-10T04:30:00Z",
                 ends_at="2030-05-12T04:30:00Z", correction_note="Organiser moved the dates")
    out = client.get(f"/v1/events/{id_}").json()
    assert out["event_status"] == "postponed" and out["starts_at"] == "2030-05-10T04:30:00Z"
    assert out["previous_starts_at"] == "2030-03-10T04:30:00Z"
    assert out["previous_ends_at"] == "2030-03-12T04:30:00Z"
    # A later wording fix must not lose the old dates.
    desk.correct("events", id_, summary="Reworded", correction_note="Wording")
    assert client.get(f"/v1/events/{id_}").json()["previous_starts_at"] == "2030-03-10T04:30:00Z"


def test_postponed_without_new_date(client, desk):
    id_ = desk.publish("events", event(starts_at="2030-03-10T04:30:00Z", ends_at="2030-03-12T04:30:00Z"))["id"]
    desk.correct("events", id_, event_status="postponed", dates_tbc=True, starts_at=None, ends_at=None,
                 correction_note="New date to come")
    out = client.get(f"/v1/events/{id_}").json()
    assert out["starts_at"] is None and out["starts_at_local"] is None and out["dates_tbc"] is True
    assert out["previous_starts_at"] == "2030-03-10T04:30:00Z"


def test_cancelled_event_stays_listed_and_labelled(client, desk):
    id_ = desk.publish("events", event())["id"]
    desk.correct("events", id_, event_status="cancelled", correction_note="Cancelled by organiser")
    assert client.get("/v1/events").json()["items"][0]["event_status"] == "cancelled"
    assert public_ids(client, "events", status="scheduled") == []
    assert public_ids(client, "events", status="cancelled") == [id_]
