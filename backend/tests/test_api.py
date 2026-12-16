from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models.identity import PlatformRole, User
from app.models.market import Market, RateProvider
from app.services.rates import ingest_quote
from tests.conftest import register


def make_admin(client, db):
    h = register(client, "admin@example.com")
    u = db.scalar(select(User).where(User.email == "admin@example.com"))
    u.platform_role = PlatformRole.admin
    db.commit()
    return h


def test_register_login_me(client):
    h = register(client)
    assert client.get("/v1/me", headers=h).json()["email"] == "a@example.com"
    assert client.post("/v1/auth/register", json={"email": "A@example.com", "password": "password123",
                                                  "full_name": "x"}).status_code == 409
    r = client.post("/v1/auth/login", json={"email": "a@example.com", "password": "wrong-pass"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "INVALID_CREDENTIALS"


def test_me_requires_auth(client):
    r = client.get("/v1/me")
    assert r.status_code == 401 and r.json()["error"]["code"] == "UNAUTHENTICATED"


def test_calculator_api_matches_service(client):
    r = client.post("/v1/calculations/metal", json={"weight": "10", "rate": "7000",
                    "reference_fineness": 1000, "target_fineness": 916})
    assert r.status_code == 200 and r.json()["metal_value"] == "64120.00"
    bad = client.post("/v1/calculations/metal", json={"weight": "-1", "rate": "7000",
                      "reference_fineness": 1000, "target_fineness": 916})
    assert bad.status_code == 422 and bad.json()["error"]["code"] == "VALIDATION_FAILED"


def test_organisation_create(client):
    h = register(client)
    r = client.post("/v1/organisations", json={"name": "Shree Jewellers", "city": "Kolkata"}, headers=h)
    assert r.status_code == 201
    orgs = client.get("/v1/me/organisations", headers=h).json()
    assert orgs[0]["role"] == "owner"


def _setup_market(db):
    m = Market(code="IN-NATIONAL", name="India")
    p = RateProvider(code="P1", name="Provider", stale_after_seconds=300)
    db.add_all([m, p])
    db.flush()
    return m, p


def _quote(**kw):
    return {"provider_quote_id": "q1", "metal": "gold", "fineness": 999, "rate_type": "indicative",
            "tax_basis": "tax_exclusive", "price": "76000", "unit": "10g",
            "as_of": datetime.now(UTC)} | kw


def test_fr01_duplicate_quote_idempotent_and_stale_flag(client, db):
    m, p = _setup_market(db)
    assert ingest_quote(db, p, m, _quote()).created
    assert not ingest_quote(db, p, m, _quote()).created
    ingest_quote(db, p, m, _quote(provider_quote_id="old", fineness=916,
                                  as_of=datetime.now(UTC) - timedelta(hours=1)))
    db.commit()
    rates = client.get("/v1/rates/latest").json()
    by_f = {r["fineness"]: r for r in rates}
    assert by_f[999]["price_per_gram"] == "7600.00" and by_f[999]["stale"] is False
    assert by_f[916]["stale"] is True


def test_fr01_rejects_future_and_bad_unit(db):
    import pytest

    from app.core.errors import ApiError
    m, p = _setup_market(db)
    with pytest.raises(ApiError):
        ingest_quote(db, p, m, _quote(as_of=datetime.now(UTC) + timedelta(hours=1)))
    with pytest.raises(ApiError):
        ingest_quote(db, p, m, _quote(provider_quote_id="q2", unit="tola"))


def test_manual_rate_requires_admin(client, db):
    m, _ = _setup_market(db)
    db.commit()
    body = {"market_id": str(m.id), "metal": "gold", "fineness": 999, "price": "76500",
            "as_of": datetime.now(UTC).isoformat(), "reason": "Feed outage"}
    assert client.post("/v1/admin/rates", json=body, headers=register(client)).status_code == 403
    r = client.post("/v1/admin/rates", json=body, headers=make_admin(client, db))
    assert r.status_code == 201 and r.json()["is_manual"] is True
