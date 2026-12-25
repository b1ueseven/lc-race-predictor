import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from coach_api import db as dbmod
from coach_api import live_models
from coach_api.main import app
from racepred.models import live


@pytest.fixture()
def engine():
    """In-memory SQLite, or a real Postgres when TEST_DATABASE_URL is set (emptied for each test)."""
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        eng = dbmod.make_engine(url)
        dbmod.Base.metadata.drop_all(eng)
    else:
        eng = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        dbmod.sqlite_setup(eng)
    dbmod.init_db(eng)
    return eng


@pytest.fixture(autouse=True)
def shipped_weights():
    """Weights learned in one test must not reach the next."""
    live.use(None)
    live_models._looked = None
    yield
    live.use(None)


@pytest.fixture()
def client(engine):
    Session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    # Its own MonkeyPatch, so a test calling monkeypatch.undo() keeps the test database.
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(dbmod, "SessionLocal", Session)
        mp.setattr("coach_api.main.init_db", lambda: None)
        with TestClient(app) as c:
            yield c


def signup(c, email="head@example.com", team="Test HS"):
    r = c.post("/auth/signup", json={"team_name": team, "name": "Head Coach", "email": email,
                                     "password": "correct-horse-1"})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def coach(client):
    signup(client)
    return client
