"""Download or delete a whole team."""

import csv
import io
import zipfile
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from coach_api import team_data
from coach_api.db import Base
from coach_api.main import app
from coach_api.routers import team_data as routes

from .conftest import signup

PASSWORD = "correct-horse-1"
# Not about any one team.
SHARED = {"login_tries", "founding_settings", "founding_requests", "model_updates", "kept_totals"}


def counts(engine):
    with engine.connect() as c:
        return {t.name: c.scalar(select(func.count()).select_from(t)) for t in Base.metadata.sorted_tables}


def ok(r):
    assert r.status_code == 200, r.text
    return r.json()


def fill(c, last="Ruiz"):
    """A team with something in most tables."""
    ids = [ok(c.post("/athletes", json={"first_name": f, "last_name": last, "sex": "F", "grad_year": 2028, "notes": "=1+1"}))["id"]
           for f in ("Ana", "Bea")]
    for i in ids:
        ok(c.post(f"/athletes/{i}/marks", json={"date": "2026-04-10", "event": "400m", "mark": 60.5, "meet": "Opener"}))
        ok(c.post(f"/athletes/{i}/workouts", json={"date": "2026-04-06", "workout_type": "Special endurance",
                                                   "distance_m": 300, "rep_times": [44.1, 45], "effort": 95}))
        ok(c.put(f"/athletes/{i}/mileage", json={"week_start": "2026-04-06", "miles": 12}))
    link = ok(c.post(f"/athletes/{ids[0]}/shares", json={"label": "Family"}))
    meet = ok(c.post("/meets", json={"name": "Finals", "date": "2026-05-20", "venue": "outdoor"}))
    ok(c.post(f"/meets/{meet['id']}/entries", json={"event": "400m", "athlete_ids": ids}))
    ok(c.post(f"/meets/{meet['id']}/relays", json={"relay": "4x400", "sex": "F"}))
    ok(c.post("/formulas", json={"name": "F", "target_event": "400m", "source_event": "200m", "source_mark": "pr",
                                 "multiplier": 2, "offset": 4}))
    ok(c.post("/auth/coaches", json={"name": "Asst", "email": f"asst-{last}@example.com".lower(), "password": "temporary-1", "role": "assistant"}))
    ok(c.post("/imports/athletic/commit", json={
        "text": "100 Meters\nAge\tGr\tAthlete\tPB\tSB\t\n16\t10\tZoe Nobody\t13.10\t13.10\t\n13.10\nMeets\n4/10\tOpener\n",
        "kind": "outdoor", "year": 2025, "sex": "F", "choices": {"Zoe Nobody": "skip"}}))
    return ids, link["token"]


def unzip(r):
    assert r.status_code == 200, r.text
    z = zipfile.ZipFile(io.BytesIO(r.content))
    return {n: list(csv.DictReader(io.StringIO(z.read(n).decode("utf-8-sig")))) for n in z.namelist() if n.endswith(".csv")}


@pytest.fixture()
def rival(coach):
    c = TestClient(app)
    signup(c, "rival@example.com", "Rival HS")
    fill(c, "Okafor")
    return c


def test_download_has_everything_and_only_this_team(coach, rival, engine):
    ids, token = fill(coach)
    r = coach.get("/team/export")
    assert 'filename="Test-HS-Gressen-' in r.headers["content-disposition"]
    files = unzip(r)
    assert {a["first_name"] for a in files["athletes.csv"]} == {"Ana", "Bea"}
    assert [m["athlete"] for m in files["races.csv"]] == ["Ana Ruiz", "Bea Ruiz"]
    assert files["races.csv"][0]["entered_by_name"] == "Head Coach"
    assert files["workouts.csv"][0]["rep_times"] == "44.1; 45.0" and files["workout-effort.csv"][0]["percent"] == "95.0"
    assert {c["email"] for c in files["coaches.csv"]} == {"head@example.com", "asst-ruiz@example.com"}
    assert len(files["meet-entries.csv"]) == 2 and len(files["shared-reports.csv"]) == 1
    assert files["athletes.csv"][0]["notes"] == "'=1+1"  # not run as a formula
    everything = str(files)
    assert "Okafor" not in everything and "Rival" not in everything
    assert token not in everything and "scrypt" not in everything
    # Every table that has rows of this team's is in the file.
    filled = {t for t, n in counts(engine).items() if n and team_data.owner_column(Base.metadata.tables[t])}
    names = {f"{team_data.FILES.get(t, t.replace('_', '-'))}.csv" for t in filled}
    assert names <= set(files) and len(names) >= 10


def test_every_table_is_either_a_teams_or_known_not_to_be():
    """A new table has to say whose rows it holds, or the download and delete would miss it."""
    about_coaches = {"teams", "coaches", "coach_settings", "coach_security", "memberships"}
    for t in Base.metadata.sorted_tables:
        assert team_data.owner_column(t) or t.name in about_coaches | SHARED, t.name


def test_delete_removes_every_row_and_leaves_other_teams(coach, engine):
    ids, token = fill(coach)
    assert coach.get(f"/share/{token}").status_code == 200
    other = TestClient(app)
    signup(other, "rival@example.com", "Rival HS")
    alone = counts(engine)
    fill(other, "Okafor")
    before = counts(engine)
    ok(coach.post("/team/delete", json={"team_name": " test  hs", "password": PASSWORD}))
    after = counts(engine)
    for t in after:
        if t not in SHARED:
            mine = alone[t] - (1 if t in ("teams", "coaches", "memberships") else 0)
            assert after[t] == before[t] - mine, t
    assert coach.get("/auth/me").status_code == 401
    assert other.get(f"/share/{token}").status_code == 404
    assert len(other.get("/athletes").json()) == 2
    # The email is free again, and the assistant's login is gone too.
    assert other.post("/auth/login", json={"email": "asst-ruiz@example.com", "password": "temporary-1"}).status_code == 401
    signup(TestClient(app), "head@example.com", "Test HS")


def test_delete_needs_the_name_and_password(coach):
    assert coach.post("/team/delete", json={"team_name": "Other", "password": PASSWORD}).status_code == 422
    r = coach.post("/team/delete", json={"team_name": "Test HS", "password": "nope"})
    assert r.status_code == 400 and "password" in r.json()["detail"]
    for _ in range(5):
        r = coach.post("/team/delete", json={"team_name": "Test HS", "password": "nope"})
    assert r.status_code == 429
    assert coach.get("/auth/me").status_code == 200


def test_only_head_coaches(coach):
    ok(coach.post("/auth/coaches", json={"name": "A", "email": "a@example.com", "password": "temporary-1", "role": "assistant"}))
    a = TestClient(app)
    ok(a.post("/auth/login", json={"email": "a@example.com", "password": "temporary-1"}))
    ok(a.put("/auth/password", json={"current_password": "temporary-1", "new_password": "my-own-pass-1"}))
    assert a.get("/team/export").status_code == 403
    assert a.post("/team/delete", json={"team_name": "Test HS", "password": "my-own-pass-1"}).status_code == 403


def test_the_owners_team_cant_be_deleted(coach, monkeypatch):
    monkeypatch.setattr(routes, "settings", replace(routes.settings, owner_email="head@example.com"))
    assert coach.post("/team/delete", json={"team_name": "Test HS", "password": PASSWORD}).status_code == 409


def test_removing_a_coach_deletes_the_account_but_keeps_what_they_logged(coach, engine):
    ok(coach.post("/auth/coaches", json={"name": "A", "email": "a@example.com", "password": "temporary-1", "role": "assistant"}))
    a = TestClient(app)
    ok(a.post("/auth/login", json={"email": "a@example.com", "password": "temporary-1"}))
    ok(a.put("/auth/password", json={"current_password": "temporary-1", "new_password": "my-own-pass-1"}))
    ok(a.post("/athletes", json={"first_name": "Ana", "last_name": "Ruiz", "sex": "F"}))
    i = a.get("/athletes").json()[0]["id"]
    ok(a.post(f"/athletes/{i}/marks", json={"date": "2026-04-10", "event": "400m", "mark": 60.5}))
    cid = next(c["id"] for c in coach.get("/auth/coaches").json() if c["name"] == "A")
    ok(coach.delete(f"/auth/coaches/{cid}"))
    n = counts(engine)
    assert (n["coaches"], n["marks"]) == (1, 1)
    assert a.get("/auth/me").status_code == 401
