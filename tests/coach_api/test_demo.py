"""The demo team: open to anyone, changes nothing, and never mixes with real teams (demo.py)."""

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from coach_api import coach_inputs as C
from coach_api import db as dbmod
from coach_api import demo as D
from coach_api.main import app
from coach_api.models import Athlete, Mark, Meet, PredictionSnapshot, Team, Workout
from coach_api.training import mark_rows

from .conftest import signup

# Reached without a login, so the demo has no say in them.
PUBLIC_WRITES = {"/auth/signup", "/auth/login", "/auth/logout", "/auth/forgot-password", "/auth/reset-password",
                 "/demo/start", "/demo/exit",
                 "/founding/requests", "/founding/link", "/founding/setup"}


@pytest.fixture()
def visitor(client):
    assert client.post("/demo/start").json() == {"demo": True}
    return client


def routes(want_writes):
    found = [(m.upper(), path) for path, ops in app.openapi()["paths"].items() for m in ops]
    return [(m, path) for m, path in found if (m != "GET") == want_writes]


def fill(path, c):
    aid = c.get("/athletes").json()[0]["id"]
    mid = c.get("/meets").json()["meets"][0]["id"]
    return (path.replace("{athlete_id}", str(aid)).replace("{meet_id}", str(mid)).replace("{kind}", "banner")
            .replace("{coach_id}", str(D.ID_BASE + 1)).replace("{mark_id}", "1"))


def test_every_page_of_the_app_opens(visitor):
    skip = {"/openapi.json", "/docs", "/docs/oauth2-redirect", "/redoc", "/health", "/share/{token}",
            "/calendar/weekly", "/models/nightly", "/auth/signup-info", "/team/images/{kind}",  # no photo in the demo
            "/founding", "/legal/{doc}"}  # the owner's page; not found while the terms are off
    pages = [path for _, path in routes(want_writes=False) if path not in skip]
    assert len(pages) > 20
    for path in pages:
        r = visitor.get(fill(path, visitor), params={"event": "400m"} if path.endswith("candidates") else None)
        assert r.status_code == 200, (path, r.text)
    me = visitor.get("/auth/me").json()
    assert me["team_name"] == D.TEAM_NAME and me["demo_today"] == D.demo_today().isoformat()


def test_nothing_can_be_changed(visitor):
    writes = [(m, p) for m, p in routes(want_writes=True) if p not in PUBLIC_WRITES]
    assert len(writes) > 30
    for method, path in writes:
        r = visitor.request(method, fill(path, visitor), json={})
        assert r.status_code == 403 and r.headers["x-demo-blocked"] == "1", (method, path, r.status_code)
    with D.open_session() as db:  # and the demo's own database refuses, whatever asks
        with pytest.raises(Exception, match="readonly|read-only"):
            db.add(Team(name="Nope"))
            db.commit()


def test_demo_never_touches_the_app_database(visitor):
    visitor.get("/team/home")
    with dbmod.SessionLocal() as db:
        for model in (Team, Athlete, Mark, PredictionSnapshot):
            assert db.scalar(select(func.count()).select_from(model)) == 0
        assert list(mark_rows(db, "secret")) == []  # nothing for the shared models


def test_a_demo_visitor_cannot_reach_a_real_team(coach):
    a = coach.post("/athletes", json={"first_name": "Real", "last_name": "Runner", "sex": "Boys"}).json()
    m = coach.post("/meets", json={"name": "Real Meet", "date": "2027-04-10", "venue": "outdoor"}).json()
    other = TestClient(app)
    other.post("/demo/start")
    for path in (f"/athletes/{a['id']}", f"/athletes/{a['id']}/export", f"/athletes/{a['id']}/races", f"/meets/{m['id']}"):
        assert other.get(path).status_code == 404
    assert other.get("/athletes", headers={"x-team-id": "1"}).json()[0]["id"] > D.ID_BASE
    assert "Real" not in other.get("/athletes").text
    # And the real coach has no way to a demo athlete.
    assert coach.get(f"/athletes/{D.ID_BASE + 1}").status_code == 404


def test_a_real_login_wins(coach):
    assert coach.post("/demo/start").json() == {"demo": False}
    coach.cookies.set(D.DEMO_COOKIE, "1")
    assert coach.get("/auth/me").json()["team_name"] == "Test HS"
    assert coach.post("/athletes", json={"first_name": "A", "last_name": "B", "sex": "Girls"}).status_code == 200


def test_signing_up_or_logging_in_leaves_the_demo(visitor):
    signup(visitor)
    assert D.DEMO_COOKIE not in visitor.cookies
    me = visitor.get("/auth/me").json()
    assert me["team_name"] == "Test HS" and me["demo_today"] is None
    visitor.post("/auth/logout")
    assert visitor.post("/demo/start").json() == {"demo": True}
    r = visitor.post("/auth/login", json={"email": "head@example.com", "password": "correct-horse-1"})
    assert r.status_code == 200 and D.DEMO_COOKIE not in visitor.cookies


def test_an_old_login_does_not_block_the_demo(client):
    client.cookies.set(D.SESSION_COOKIE, "expired")
    assert client.get("/auth/me").status_code == 401
    r = client.post("/demo/start")
    assert r.json() == {"demo": True} and "coach_session=" in r.headers["set-cookie"]


def test_leaving_the_demo(visitor):
    visitor.post("/demo/exit")
    assert visitor.get("/auth/me").status_code == 401


def test_shared_reports_still_open_during_the_demo(coach):
    a = coach.post("/athletes", json={"first_name": "Ann", "last_name": "Lee", "sex": "Girls"}).json()
    token = coach.post(f"/athletes/{a['id']}/shares", json={}).json()["token"]
    family = TestClient(app)
    family.post("/demo/start")
    r = family.get(f"/share/{token}")
    assert r.status_code == 200 and r.json()["athlete"]["name"] == "Ann L."
    assert r.json()["as_of"] == C.today_local().isoformat()  # today, not the demo's day


def test_the_demo_day_stays_in_the_demo(visitor):
    assert visitor.get("/meets").json()["today"] == D.demo_today().isoformat()
    assert C.today_local() != D.demo_today() or date.today().timetuple()[1:3] == D.DEMO_DAY
    assert D.demo_today(date(2026, 12, 23)) == date(2026, 4, 22)
    assert D.demo_today(date(2027, 4, 21)) == date(2026, 4, 22)
    assert D.demo_today(date(2027, 4, 22)) == date(2027, 4, 22)


@pytest.mark.parametrize("year", [2026, 2027, 2028, 2031])
def test_every_server_builds_the_same_team(year):
    def rows():
        with D._make(date(year, 4, 22))() as db:
            assert db.scalar(select(Meet).where(Meet.name == D.NEXT_MEET)).date > date(year, 4, 22)
            return [(m.athlete_id, m.date, m.event, m.mark) for m in db.scalars(select(Mark).order_by(Mark.id))]
    first = rows()
    assert len(first) > 1000 and first == rows()
    assert max(r[1] for r in first) <= date(year, 4, 22)


def test_demo_accuracy_is_like_the_real_thing(visitor):
    """Races as tidy as the recipe behind them would make the app look better than it is (reports/public_numbers.md)."""
    got = visitor.get("/track-record").json()["overall"]
    assert 1.8 <= got["avg_miss_pct"] <= 2.4 and 78 <= got["in_range_pct"] <= 86


def test_demo_workouts_count_in_sprint_predictions(visitor):
    """The front page says sprint workouts count, so a visitor should find them doing it."""
    with D._make(D.demo_today())() as db:
        logged = db.scalars(select(Workout)).all()
        assert logged and max(w.date for w in logged) < D.demo_today()
        by_name = {a.name: a.id for a in db.scalars(select(Athlete)).all()}
    sprinter = visitor.get(f"/athletes/{by_name['Tobin Ashgrove']}/predictions").json()["predictions"]
    used = {p["event"]: " ".join(p["inputs_used"]) for p in sprinter}
    assert "Flying 30" in used["100m"] and "Flying 30" in used["200m"]
    assert "special endurance" in used["400m"]


def test_the_plain_link_opens_the_demo(client):
    assert client.head("/demo/open", follow_redirects=False).status_code == 303  # link previews ask this way
    client.cookies.clear()
    r = client.get("/demo/open", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/"
    assert client.get("/auth/me").json()["team_name"] == D.TEAM_NAME


def test_the_plain_link_keeps_a_coach_in_their_own_team(coach):
    r = coach.get("/demo/open", follow_redirects=False)
    assert r.headers["location"] == "/?demo=own-team" and D.DEMO_COOKIE not in coach.cookies
    assert coach.get("/auth/me").json()["team_name"] == "Test HS"


def test_the_demo_has_athletes_without_enough_races(visitor):
    rows = visitor.get("/team/home").json()["need_races"]
    assert [(r["name"], r["races"]) for r in rows] == [("Ottilie Marchbrook", 1), ("Cyrus Fennimoor", 0)]
