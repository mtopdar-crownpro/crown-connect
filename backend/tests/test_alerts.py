"""FR-13 rate alerts and notification inbox (spec TC-07)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.models.identity import User
from app.models.market import Market, RateProvider
from app.models.notifications import AlertRule, DeliveryStatus, NotificationDelivery
from app.services.notifications import MAX_ATTEMPTS, dispatch_due, notify
from app.services.rates import ingest_quote
from tests.conftest import register
from tests.test_api import make_admin


class Feed:
    """Ingests gold 999 quotes per gram, each one second newer than the last."""

    def __init__(self, db):
        self.db = db
        self.market = Market(code="IN-NATIONAL", name="India")
        self.provider = RateProvider(code="P1", name="Provider", stale_after_seconds=300)
        db.add_all([self.market, self.provider])
        db.commit()
        self.clock = datetime.now(UTC) - timedelta(seconds=120)
        self.n = 0

    def send(self, price, **kw):
        self.n += 1
        self.clock += timedelta(seconds=1)
        data = {"provider_quote_id": f"q{self.n}", "metal": "gold", "fineness": 999,
                "rate_type": "indicative", "tax_basis": "tax_exclusive", "currency": "INR",
                "price": str(price), "unit": "g", "as_of": self.clock} | kw
        res = ingest_quote(self.db, self.provider, kw.pop("market", self.market), data)
        self.db.commit()
        return res


class RecordingSender:
    name = "recording"

    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def send(self, notification, key):
        if self.fail:
            raise ConnectionError("provider down")
        self.sent.append(notification.title)


@pytest.fixture
def feed(db):
    return Feed(db)


@pytest.fixture
def h(client):
    return register(client)


def body(feed, **kw):
    return {"market_id": str(feed.market.id), "metal": "gold", "fineness": 999,
            "trigger": "above", "threshold": "7000", "unit": "g", "cooldown_seconds": 0} | kw


def create(client, h, feed, **kw):
    r = client.post("/v1/alerts", json=body(feed, **kw), headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def inbox(client, h):
    return client.get("/v1/notifications", headers=h).json()["items"]


def set_prefs(client, h, **kw):
    r = client.put("/v1/me/preferences", json=kw, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


# --- Acceptance criteria -------------------------------------------------------------------


def test_crossing_7000_from_6990_to_7010_notifies_once(client, h, feed):
    feed.send(6990)
    alert = create(client, h, feed)
    assert alert["state"] == "armed"
    feed.send(7010)
    items = inbox(client, h)
    assert len(items) == 1
    assert items[0]["category"] == "rate_alert" and items[0]["read_at"] is None
    assert items[0]["data"]["alert_id"] == alert["id"]
    assert items[0]["data"]["price"] == "7010.00" and items[0]["data"]["threshold"] == "7000.00"


def test_duplicate_quote_does_not_resend(client, h, feed):
    feed.send(6990)
    create(client, h, feed)
    feed.send(7010, provider_quote_id="dup")
    assert not feed.send(7010, provider_quote_id="dup").created
    assert len(inbox(client, h)) == 1


def test_persistent_above_threshold_does_not_resend(client, h, feed):
    feed.send(6990)
    create(client, h, feed)
    for price in (7010, 7010, 7020, 7050):
        feed.send(price)
    assert len(inbox(client, h)) == 1


def test_stale_quote_sends_none_and_leaves_state(client, h, feed):
    feed.send(6990)
    create(client, h, feed)
    # Newer than the last observation, so only its staleness can rule it out.
    feed.provider.stale_after_seconds = 60
    feed.send(7010, as_of=datetime.now(UTC) - timedelta(seconds=90))
    assert inbox(client, h) == []
    feed.send(7010, as_of=datetime.now(UTC))
    assert len(inbox(client, h)) == 1


@pytest.mark.parametrize("mismatch", [
    {"metal": "silver"}, {"fineness": 916}, {"rate_type": "ask"},
    {"tax_basis": "tax_inclusive"}, {"currency": "USD"},
])
def test_mismatched_quote_sends_none(client, h, feed, mismatch):
    feed.send(6990)
    create(client, h, feed)
    feed.send(7010, **mismatch)
    assert inbox(client, h) == []


def test_quote_for_another_market_sends_none(client, h, feed, db):
    other = Market(code="IN-MH-MUMBAI", name="Mumbai", is_regional=True)
    db.add(other)
    db.commit()
    feed.send(6990)
    create(client, h, feed)
    feed.send(7010, market=other)
    assert inbox(client, h) == []


def test_unsubscribe_disables_marketing_push_and_persists(client, h, db):
    set_prefs(client, h, marketing_consent=True)
    user = db.scalar(select(User))
    assert notify(db, user, "marketing", "Offer", "Body", dedup_key="m1", push=True)
    db.commit()
    set_prefs(client, h, marketing_consent=False)
    assert client.get("/v1/me", headers=h).json()["marketing_consent"] is False
    sender = RecordingSender()
    dispatch_due(db, sender)
    assert sender.sent == []
    db.refresh(user)
    assert notify(db, user, "marketing", "Offer 2", "Body", dedup_key="m2", push=True) is None


# --- Crossing, re-arm, cooldown -------------------------------------------------------------


def test_rearms_only_after_crossing_back(client, h, feed):
    feed.send(6990)
    create(client, h, feed)
    for price in (7010, 6990, 7010):
        feed.send(price)
    assert len(inbox(client, h)) == 2


def test_below_trigger(client, h, feed):
    feed.send(7010)
    create(client, h, feed, trigger="below")
    for price in (6990, 6980):
        feed.send(price)
    assert len(inbox(client, h)) == 1


def test_already_above_when_created_waits_for_a_crossing(client, h, feed):
    feed.send(7010)
    assert create(client, h, feed)["state"] == "triggered"
    feed.send(7020)
    assert inbox(client, h) == []
    feed.send(6990)
    feed.send(7000)  # reaching the threshold counts
    assert len(inbox(client, h)) == 1


def test_first_fresh_observation_only_sets_the_baseline(client, h, feed):
    feed.send(6990, as_of=datetime.now(UTC) - timedelta(hours=1))
    assert create(client, h, feed)["state"] == "pending"
    feed.send(7010)
    assert inbox(client, h) == []


def test_out_of_order_quote_is_ignored(client, h, feed):
    feed.send(6990)
    create(client, h, feed)
    feed.send(7010, as_of=feed.clock - timedelta(seconds=30))
    assert inbox(client, h) == []


def test_cooldown_suppresses_repeat_crossings(client, h, feed, db):
    feed.send(6990)
    create(client, h, feed, cooldown_seconds=3600)
    for price in (7010, 6990, 7010, 6990):
        feed.send(price)
    assert len(inbox(client, h)) == 1
    rule = db.scalar(select(AlertRule).execution_options(populate_existing=True))
    rule.last_triggered_at = datetime.now(UTC) - timedelta(seconds=3601)
    db.commit()
    feed.send(7010)
    assert len(inbox(client, h)) == 2


def test_threshold_unit_is_normalised(client, h, feed):
    feed.send(6990)
    create(client, h, feed, threshold="70000", unit="10g")
    feed.send(6999)
    assert inbox(client, h) == []
    feed.send(7010)
    assert inbox(client, h)[0]["data"]["price"] == "70100.00"


def test_percent_change_uses_prior_close_and_resets_daily(client, h, feed, db):
    # Put the market at local midday so "previous day" is the same whenever the test runs.
    feed.market.timezone = f"Etc/GMT{datetime.now(UTC).hour - 12:+d}"
    db.commit()
    feed.send(7000, as_of=datetime.now(UTC) - timedelta(days=2))
    feed.send(7010)
    alert = create(client, h, feed, trigger="percent_change", threshold="1")
    assert alert["state"] == "armed" and alert["baseline"] == "prior_close"
    feed.send(7060)
    assert inbox(client, h) == []
    feed.send(6930)  # a fall of exactly 1% counts too
    feed.send(6920)
    items = inbox(client, h)
    assert len(items) == 1
    assert items[0]["data"]["baseline_price"] == "7000.00"
    assert items[0]["data"]["change_percent"] == "-1.00"
    # A new close is a new baseline, so the rule starts the day armed.
    feed.send(6800, as_of=datetime.now(UTC) - timedelta(days=1, hours=12))
    feed.send(6900)
    assert len(inbox(client, h)) == 2


def test_expired_and_paused_alerts_do_not_fire(client, h, feed, db):
    feed.send(6990)
    create(client, h, feed, expires_at=(datetime.now(UTC) + timedelta(days=1)).isoformat())
    paused = create(client, h, feed)
    client.patch(f"/v1/alerts/{paused['id']}", json={"is_active": False}, headers=h)
    rule = db.get(AlertRule, uuid.UUID(next(
        a["id"] for a in client.get("/v1/alerts", headers=h).json() if a["id"] != paused["id"])))
    rule.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db.commit()
    feed.send(7010)
    assert inbox(client, h) == []


def test_admin_manual_rate_triggers_alert(client, h, feed, db):
    feed.send(6990)
    create(client, h, feed)
    r = client.post("/v1/admin/rates", headers=make_admin(client, db), json={
        "market_id": str(feed.market.id), "metal": "gold", "fineness": 999, "price": "70100",
        "as_of": datetime.now(UTC).isoformat(), "reason": "Feed outage"})
    assert r.status_code == 201
    assert len(inbox(client, h)) == 1


# --- Alert CRUD ------------------------------------------------------------------------------


def test_alert_crud_and_ownership(client, h, feed):
    feed.send(6990)
    a = create(client, h, feed)
    other = register(client, "b@example.com")
    assert client.get("/v1/alerts", headers=other).json() == []
    url = f"/v1/alerts/{a['id']}"
    assert client.patch(url, json={"threshold": "1"}, headers=other).status_code == 404
    assert client.delete(url, headers=other).status_code == 404
    assert client.get("/v1/alerts").status_code == 401

    r = client.patch(url, json={"threshold": "6980", "label": "Buy"}, headers=h)
    assert r.status_code == 200
    # The edited condition is already met, so it must not fire until it is crossed again.
    assert r.json()["threshold"] == "6980.00" and r.json()["state"] == "triggered"
    assert client.get("/v1/alerts", headers=h).json()[0]["label"] == "Buy"
    assert client.delete(url, headers=h).status_code == 204
    assert client.get("/v1/alerts", headers=h).json() == []


def test_deleting_an_alert_keeps_the_inbox_and_cancels_push(client, h, feed, db):
    feed.send(6990)
    a = create(client, h, feed, channels=["inbox", "push"])
    feed.send(7010)
    assert client.delete(f"/v1/alerts/{a['id']}", headers=h).status_code == 204
    assert inbox(client, h)[0]["push_status"] == "cancelled"
    sender = RecordingSender()
    assert dispatch_due(db, sender) == 0 and sender.sent == []


def test_user_can_rearm(client, h, feed):
    feed.send(6990)
    a = create(client, h, feed, cooldown_seconds=3600)
    feed.send(7010)
    r = client.patch(f"/v1/alerts/{a['id']}", json={"rearm": True}, headers=h)
    assert r.json()["state"] == "armed"
    feed.send(7020)
    assert len(inbox(client, h)) == 2


@pytest.mark.parametrize("bad", [
    {"threshold": "0"}, {"unit": "tola"}, {"channels": ["sms"]}, {"cooldown_seconds": -1},
    {"trigger": "percent_change", "threshold": "101"},
    {"expires_at": "2020-01-01T00:00:00Z"}, {"expires_at": "2099-01-01T00:00:00"},
])
def test_create_validation(client, h, feed, bad):
    feed.send(6990)
    r = client.post("/v1/alerts", json=body(feed, **bad), headers=h)
    assert r.status_code == 422, r.text
    assert r.json()["error"]["code"] == "VALIDATION_FAILED"


def test_create_checks_market_support(client, h, feed):
    r = client.post("/v1/alerts", json=body(feed), headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "ALERT_UNSUPPORTED_QUOTE"
    r = client.post("/v1/alerts", json=body(feed, market_id=str(uuid.uuid4())), headers=h)
    assert r.status_code == 404


def test_patch_validates_the_merged_rule(client, h, feed):
    feed.send(6990)
    a = create(client, h, feed)
    url = f"/v1/alerts/{a['id']}"
    for bad in ({"threshold": None}, {"trigger": "percent_change"}, {"fineness": 750}):
        assert client.patch(url, json=bad, headers=h).status_code == 422, bad
    assert client.patch(url, json={"expires_at": None}, headers=h).status_code == 200


# --- Inbox -----------------------------------------------------------------------------------


def test_inbox_pagination_read_and_ownership(client, h, db):
    user = db.scalar(select(User))
    for i in range(5):
        notify(db, user, "security", f"n{i}", "Body", dedup_key=f"k{i}")
    db.commit()
    seen, cursor = [], None
    while True:
        params = {"limit": 2} | ({"cursor": cursor} if cursor else {})
        page = client.get("/v1/notifications", params=params, headers=h).json()
        seen += [n["title"] for n in page["items"]]
        cursor = page["next_cursor"]
        if not cursor:
            break
    assert seen == ["n4", "n3", "n2", "n1", "n0"] and page["unread_count"] == 5

    nid = inbox(client, h)[0]["id"]
    other = register(client, "b@example.com")
    assert client.post(f"/v1/notifications/{nid}/read", headers=other).status_code == 404
    first = client.post(f"/v1/notifications/{nid}/read", headers=h).json()["read_at"]
    assert first
    assert client.post(f"/v1/notifications/{nid}/read", headers=h).json()["read_at"] == first
    unread = client.get("/v1/notifications", params={"unread": True}, headers=h).json()
    assert unread["unread_count"] == 4 and len(unread["items"]) == 4
    r = client.get("/v1/notifications", params={"cursor": "junk"}, headers=h)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_CURSOR"


def test_notify_deduplicates_by_key(client, h, db):
    user = db.scalar(select(User))
    a = notify(db, user, "security", "x", "Body", dedup_key="same")
    b = notify(db, user, "security", "x", "Body", dedup_key="same")
    db.commit()
    assert a.id == b.id and len(inbox(client, h)) == 1


# --- Push delivery ---------------------------------------------------------------------------


def fire_push(client, h, feed):
    feed.send(6990)
    create(client, h, feed, channels=["inbox", "push"])
    feed.send(7010)


def test_push_is_sent_once(client, h, feed, db):
    fire_push(client, h, feed)
    assert inbox(client, h)[0]["push_status"] == "pending"
    sender = RecordingSender()
    assert dispatch_due(db, sender) == 1
    assert dispatch_due(db, sender) == 0
    assert len(sender.sent) == 1 and inbox(client, h)[0]["push_status"] == "sent"


def test_inbox_only_alert_queues_no_push(client, h, feed, db):
    feed.send(6990)
    create(client, h, feed)
    feed.send(7010)
    assert inbox(client, h)[0]["push_status"] is None
    assert db.scalar(select(NotificationDelivery)) is None


def test_push_opt_out_after_queueing_is_respected(client, h, feed, db):
    fire_push(client, h, feed)
    set_prefs(client, h, push_enabled=False)
    sender = RecordingSender()
    dispatch_due(db, sender)
    assert sender.sent == [] and inbox(client, h)[0]["push_status"] == "cancelled"


def test_quiet_hours_hold_push_but_not_inbox(client, h, feed, db):
    set_prefs(client, h, quiet_hours={"start": "22:00", "end": "07:00",
                                      "timezone": "Asia/Kolkata"})
    fire_push(client, h, feed)
    assert len(inbox(client, h)) == 1
    day = (datetime.now(UTC) + timedelta(days=1)).date()
    at = lambda hh, mm: datetime(day.year, day.month, day.day, hh, mm, tzinfo=UTC)
    sender = RecordingSender()
    assert dispatch_due(db, sender, now=at(18, 0)) == 0  # 23:30 IST
    assert dispatch_due(db, sender, now=at(18, 0) + timedelta(hours=7, minutes=29)) == 0  # 06:59
    assert dispatch_due(db, sender, now=at(18, 0) + timedelta(hours=7, minutes=30)) == 1  # 07:00


def test_security_push_ignores_quiet_hours(client, h, db):
    set_prefs(client, h, quiet_hours={"start": "00:00", "end": "23:59", "timezone": "UTC"})
    user = db.scalar(select(User))
    notify(db, user, "security", "New sign-in", "Body", dedup_key="s1", push=True)
    db.commit()
    noon = datetime.now(UTC).replace(hour=12) + timedelta(days=1)
    assert dispatch_due(db, RecordingSender(), now=noon) == 1


@pytest.mark.parametrize("bad", [
    {"start": "25:00", "end": "07:00"}, {"start": "22:00"},
    {"start": "22:00", "end": "22:00"}, {"start": "22:00", "end": "07:00", "timezone": "Mars/X"},
])
def test_quiet_hours_validation(client, h, bad):
    assert client.put("/v1/me/preferences", json={"quiet_hours": bad}, headers=h).status_code == 422


def test_quiet_hours_can_be_cleared(client, h):
    set_prefs(client, h, quiet_hours={"start": "22:00", "end": "07:00"})
    assert set_prefs(client, h, quiet_hours=None)["preferences"]["quiet_hours"] is None


def test_push_retries_with_backoff_then_gives_up(client, h, feed, db):
    fire_push(client, h, feed)
    bad, now = RecordingSender(fail=True), datetime.now(UTC)
    dispatch_due(db, bad, now=now)
    d = db.scalar(select(NotificationDelivery))
    assert d.status == DeliveryStatus.pending and d.attempts == 1 and d.next_attempt_at > now
    dispatch_due(db, bad, now=now)  # not due yet
    assert d.attempts == 1
    for i in range(1, MAX_ATTEMPTS + 2):
        dispatch_due(db, bad, now=now + timedelta(days=i))
    assert d.status == DeliveryStatus.failed and d.attempts == MAX_ATTEMPTS
    assert "provider down" in d.last_error
    assert len(inbox(client, h)) == 1
