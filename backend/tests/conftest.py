import os

os.environ["CC_DATABASE_URL"] = os.environ.get(
    "CC_TEST_DATABASE_URL", "postgresql+psycopg://crown:crown@localhost:5432/crown_test"
)

import pytest
from fastapi.testclient import TestClient

import app.models
from app.core.db import Base, SessionLocal, engine
from app.main import app


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    with SessionLocal() as s:
        yield s


def register(client, email="a@example.com"):
    r = client.post("/v1/auth/register", json={"email": email, "password": "password123",
                                               "full_name": "Test User"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def desk(client, db):
    from tests.content_helpers import Desk

    return Desk(client, db)
