"""End-to-end tests of the coach API on an in-memory database."""

import io
from datetime import date, timedelta

import openpyxl
from fastapi.testclient import TestClient

from coach_api.main import app

from .conftest import signup

TODAY = date.today()


def d(days_ago):
    return (TODAY - timedelta(days=days_ago)).isoformat()


def add_athlete(c, **kw):
    body = {"first_name": "Sam", "last_name": "Runner", "sex": "Boys", "grad_year": 2027,
            "event_group": "400"} | kw
    r = c.post("/athletes", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_login_required(client):
    assert client.get("/athletes").status_code == 401


def test_signup_login_logout(client):
    signup(client)
    assert client.get("/auth/me").json()["role"] == "head"
    client.post("/auth/logout")
    assert client.get("/athletes").status_code == 401
    r = client.post("/auth/login", json={"email": "head@example.com", "password": "wrong-password"})
    assert r.status_code == 401
    r = client.post("/auth/login", json={"email": "HEAD@example.com", "password": "correct-horse-1"})
    assert r.status_code == 200


def test_teams_cannot_see_each_other(engine, client):
    signup(client)
    a = add_athlete(client)
    other = TestClient(app)
    signup(other, email="other@example.com", team="Rival HS")
    assert other.get("/athletes").json() == []
    assert other.get(f"/athletes/{a['id']}").status_code == 404
    assert other.post(f"/athletes/{a['id']}/marks",
                      json={"date": d(1), "event": "400m", "mark": 52.0}).status_code == 404
    mark = client.post(f"/athletes/{a['id']}/marks", json={"date": d(1), "event": "400m", "mark": 52.0}).json()
    assert other.delete(f"/marks/{mark['mark']['id']}").status_code == 404


def test_predictions_update_on_each_new_mark(coach):
    a = add_athlete(coach)
    r = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(20), "event": "200m", "mark": "23.10"})
    assert r.status_code == 200, r.text
    preds = {p["event"]: p for p in r.json()["predictions"]["predictions"]}
    assert {"100m", "200m", "400m"} <= set(preds)
    first_400 = preds["400m"]["prediction"]
    assert not preds["400m"]["has_own_mark"]

    r = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(5), "event": "400m", "mark": "51.20"})
    preds = {p["event"]: p for p in r.json()["predictions"]["predictions"]}
    assert preds["400m"]["prediction"] != first_400
    assert preds["400m"]["has_own_mark"]
    assert preds["400m"]["range_low"] < preds["400m"]["prediction"] < preds["400m"]["range_high"]
    assert "800m" in preds  # a 400 is a middle-distance input too

    prof = r.json()["predictions"]["profile"]
    assert prof["limiter"] in ("Balanced", "Top-End Speed", "Speed Endurance", "Special Endurance")

    hist = coach.get(f"/athletes/{a['id']}/history").json()
    assert len(hist["snapshots"]) == 2
    assert hist["season_bests"]["400m"] == 51.2
    roster = coach.get("/athletes").json()
    assert roster[0]["summary"]["predictions"]["400m"][0] == preds["400m"]["prediction"]


def test_timeline_scores_prediction_before_each_race(coach):
    a = add_athlete(coach)
    for days, mark in ((60, 52.5), (40, 52.0), (20, 51.6), (5, 51.1)):
        coach.post(f"/athletes/{a['id']}/marks", json={"date": d(days), "event": "400m", "mark": mark})
    season = coach.get(f"/athletes/{a['id']}").json()["current_season_id"]
    tl = coach.get(f"/athletes/{a['id']}/history", params={"season_id": season}).json()["timeline"]
    assert len(tl) == 3  # every race but the first had marks before it
    for row in tl:
        assert row["event"] == "400m"
        assert abs(row["error"] - (row["actual"] - row["predicted"])) < 0.011


def test_hand_times_and_relay_splits(coach):
    a = add_athlete(coach)
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(3), "event": "200m", "mark": 23.0,
                                                    "hand_timed": True})
    r = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(2), "event": "400m", "mark": 50.5,
                                                        "kind": "relay_split"})
    assert r.status_code == 200
    p400 = next(p for p in r.json()["predictions"]["predictions"] if p["event"] == "400m")
    assert any("4x400 split" in x for x in p400["inputs_used"])
    assert any("200 best 23.24" in x for x in p400["inputs_used"])
    bad = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(2), "event": "300m", "mark": 40,
                                                          "kind": "relay_split"})
    assert bad.status_code == 422


def test_workouts_are_optional_and_refine(coach):
    a = add_athlete(coach)
    base = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(10), "event": "200m", "mark": 23.5}).json()
    before = next(p for p in base["predictions"]["predictions"] if p["event"] == "400m")
    r = coach.post(f"/athletes/{a['id']}/workouts", json={
        "date": d(3), "workout_type": "Special endurance", "distance_m": 300,
        "rep_times": "38.2, 38.9, 39.5", "fatigue": 3, "rest_min": 10})
    assert r.status_code == 200, r.text
    after = next(p for p in r.json()["predictions"]["predictions"] if p["event"] == "400m")
    assert after["prediction"] != before["prediction"]
    assert any("300 special endurance" in x for x in after["inputs_used"])
    # A tempo session is stored but doesn't change predictions.
    r2 = coach.post(f"/athletes/{a['id']}/workouts", json={"date": d(2), "workout_type": "Tempo",
                                                            "distance_m": 200, "rep_times": [30, 30]})
    again = next(p for p in r2.json()["predictions"]["predictions"] if p["event"] == "400m")
    assert again["prediction"] == after["prediction"]


def test_workout_effort_is_saved_used_and_deleted(coach):
    from coach_api.db import SessionLocal
    from coach_api.models import WorkoutEffort
    a = add_athlete(coach)
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(10), "event": "200m", "mark": 23.5})
    body = {"date": d(3), "workout_type": "Special endurance", "distance_m": 150, "rep_times": [17.6]}
    pred = lambda r: next(p["prediction"] for p in r.json()["predictions"]["predictions"]  # noqa: E731
                          if p["event"] == "200m")
    plain = coach.post(f"/athletes/{a['id']}/workouts", json=body)
    rated = coach.post(f"/athletes/{a['id']}/workouts", json={**body, "effort": 93})
    assert plain.json()["workout"]["effort"] is None and rated.json()["workout"]["effort"] == 93
    assert pred(rated) < pred(plain)
    assert coach.post(f"/athletes/{a['id']}/workouts", json={**body, "effort": 20}).status_code == 422
    wid = rated.json()["workout"]["id"]
    assert pred(coach.delete(f"/workouts/{wid}")) == pred(plain)
    with SessionLocal() as db:
        assert db.get(WorkoutEffort, wid) is None


def test_middle_distance_and_xc(coach):
    a = add_athlete(coach, sex="F", event_group="Distance")
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(30), "event": "5000m", "mark": "19:40",
                                                    "venue": "xc"})
    r = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(10), "event": "1600m", "mark": "5:32.4"})
    preds = {p["event"]: p for p in r.json()["predictions"]["predictions"]}
    assert 300 < preds["1600m"]["prediction"] < 360
    assert "800m" in preds and not preds["800m"]["has_own_mark"]
    bad = coach.post(f"/athletes/{a['id']}/marks", json={"date": d(1), "event": "1600m", "mark": 330,
                                                          "venue": "xc"})
    assert bad.status_code == 422


def test_all_races_lists_every_season(coach):
    a = add_athlete(coach, event_group="Distance")
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(400), "event": "1600m", "mark": "5:01.0"})
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(60), "event": "5000m", "mark": "17:30",
                                                    "venue": "xc"})
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(50), "event": "5000m", "mark": "17:10",
                                                    "venue": "xc"})
    groups = coach.get(f"/athletes/{a['id']}/races").json()["seasons"]
    assert len(groups) == 2
    assert sum(len(g["marks"]) for g in groups) == 3
    assert groups[0]["start_date"] > groups[1]["start_date"]
    xc = next(g for g in groups if any(m["venue"] == "xc" for m in g["marks"]))
    assert xc["season_bests"]["xc:5000m"] == 17 * 60 + 10


def test_races_load_one_year_at_a_time(coach):
    a = add_athlete(coach, event_group="Distance")
    for day, mark in ((400, "5:01.0"), (390, "4:58.0"), (10, "4:55.0")):
        coach.post(f"/athletes/{a['id']}/marks", json={"date": d(day), "event": "1600m", "mark": mark})
    r = coach.get(f"/athletes/{a['id']}/races").json()
    years = r["years"]
    assert sum(y["races"] for y in years) == 3
    assert [y["year"] for y in years] == sorted({y["year"] for y in years}, reverse=True)
    newest = coach.get(f"/athletes/{a['id']}/races?year={years[0]['year']}").json()
    assert all(m["date"].startswith(str(years[0]["year"])) for g in newest["seasons"] for m in g["marks"])
    assert sum(len(g["marks"]) for g in newest["seasons"]) == years[0]["races"]
    assert newest["years"] == years
    empty = coach.get(f"/athletes/{a['id']}/races?year=1990").json()
    assert empty["seasons"] == []


def test_season_history_is_kept(coach):
    a = add_athlete(coach)
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(400), "event": "400m", "mark": 54.0})
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(10), "event": "400m", "mark": 52.0})
    seasons = coach.get(f"/athletes/{a['id']}").json()["seasons"]
    assert len(seasons) >= 2
    old = seasons[-1]
    hist = coach.get(f"/athletes/{a['id']}/history", params={"season_id": old["id"]}).json()
    assert [m["mark"] for m in hist["marks"]] == [54.0]


def test_delete_athlete_removes_everything(coach):
    a = add_athlete(coach)
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(3), "event": "400m", "mark": 52})
    coach.post(f"/athletes/{a['id']}/workouts", json={"date": d(3), "workout_type": "Tempo"})
    exported = coach.get(f"/athletes/{a['id']}/export").json()
    assert len(exported["marks"]) == 1 and len(exported["workouts"]) == 1
    assert coach.delete(f"/athletes/{a['id']}").status_code == 200
    assert coach.get(f"/athletes/{a['id']}").status_code == 404


def test_assistant_cannot_manage_coaches(coach):
    r = coach.post("/auth/coaches", json={"name": "Asst", "email": "asst@example.com",
                                          "password": "temporary-pass-1"})
    assert r.status_code == 200
    asst = TestClient(app)
    assert asst.post("/auth/login", json={"email": "asst@example.com",
                                          "password": "temporary-pass-1"}).status_code == 200
    assert asst.put("/auth/password", json={"current_password": "temporary-pass-1",
                                            "new_password": "my-own-password-1"}).status_code == 200
    assert asst.get("/athletes").status_code == 200
    assert asst.post("/auth/coaches", json={"name": "X", "email": "x@example.com",
                                            "password": "temporary-pass-1"}).status_code == 403


# ---- imports ----------------------------------------------------------------

def _xlsx(sheets: dict) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, rows in sheets.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _upload(c, path, kind, name, content, **form):
    return c.post(path, data={"kind": kind, **form}, files={"file": (name, content)})


def test_roster_import_from_workout_log_layout(coach):
    content = _xlsx({
        "How to use": [["2027 Workout Log"]],
        "Roster": [["Athlete ID", "Name (coaches only)", "Gender", "Grad year", "Event group", "Active?"],
                   ["EX-001", "Example Athlete", "F", 2028, "400", "Yes"],
                   ["LC-001", "Jordan Lee", "F", 2027, "Sprints", "Yes"],
                   ["LC-002", "Riley Smith", "M", 2028, "Distance", "Yes"],
                   ["LC-003", "Pat Jones", "X", 2028, "Distance", "Yes"]],
    })
    pv = _upload(coach, "/imports/preview", "roster", "log.xlsx", content)
    assert pv.status_code == 200, pv.text
    pv = pv.json()
    assert pv["sheet"] == "Roster"
    mapping = pv["suggested"]
    assert mapping["code"] == 0 and mapping["full_name"] == 1 and mapping["sex"] == 2

    import json
    dry = _upload(coach, "/imports/commit", "roster", "log.xlsx", content, mapping=json.dumps(mapping),
                  sheet="Roster", dry_run="true").json()
    assert dry["created"] == 2 and dry["error_count"] == 1
    assert coach.get("/athletes").json() == []

    res = _upload(coach, "/imports/commit", "roster", "log.xlsx", content, mapping=json.dumps(mapping),
                  sheet="Roster").json()
    assert res["created"] == 2 and res["skipped"] == 1 and res["errors"][0]["row"] == 5
    names = [a["name"] for a in coach.get("/athletes").json()]
    assert names == ["Jordan Lee", "Riley Smith"]
    # Re-importing updates instead of duplicating.
    again = _upload(coach, "/imports/commit", "roster", "log.xlsx", content, mapping=json.dumps(mapping),
                    sheet="Roster").json()
    assert again["created"] == 0 and again["updated"] == 2


def test_results_import_csv(coach):
    import json
    add_athlete(coach, first_name="Jordan", last_name="Lee", sex="F")
    csv_text = ("Name,Date,Event,Time,Meet,Wind\n"
                f"Jordan Lee,{d(30)},400 Meters,1:00.12,League #1,\n"
                f"\"Lee, Jordan\",{d(20)},200m,26.8,League #2,+1.2\n"
                f"Jordan Lee,{d(10)},4x400 Relay split,59.5,League #3,\n"
                f"Jordan Lee,{d(9)},400m,DNF,League #3,\n"
                f"Nobody Here,{d(9)},400m,58.0,League #3,\n"
                f"Jordan Lee,{d(8)},Javelin,30.1,League #3,\n")
    content = csv_text.encode()
    pv = _upload(coach, "/imports/preview", "results", "results.csv", content).json()
    m = pv["suggested"]
    assert m["full_name"] == 0 and m["date"] == 1 and m["event"] == 2 and m["mark"] == 3
    res = _upload(coach, "/imports/commit", "results", "results.csv", content, mapping=json.dumps(m)).json()
    assert res["created"] == 3 and res["skipped"] == 1 and res["error_count"] == 2
    a = coach.get("/athletes").json()[0]
    assert a["summary"] and "400m" in a["summary"]["predictions"]
    hist = coach.get(f"/athletes/{a['id']}/history").json()
    by_event = {(m["event"], m["kind"]): m for m in hist["marks"]}
    assert by_event[("200m", "race")]["hand_timed"] is True  # tenths sprint time
    assert by_event[("400m", "relay_split")]["mark"] == 59.5
    # Same file again: nothing duplicated.
    again = _upload(coach, "/imports/commit", "results", "results.csv", content, mapping=json.dumps(m)).json()
    assert again["created"] == 0


def test_workout_log_import(coach):
    import json
    roster = _xlsx({"Roster": [["Athlete ID", "Name (coaches only)", "Gender", "Grad year", "Event group",
                                "Active?"], ["LC-001", "Jordan Lee", "F", 2027, "400", "Yes"]]})
    rm = _upload(coach, "/imports/preview", "roster", "r.xlsx", roster).json()["suggested"]
    _upload(coach, "/imports/commit", "roster", "r.xlsx", roster, mapping=json.dumps(rm))
    from datetime import datetime
    header = ["Date", "Athlete ID", "Workout type", "Workout description", "Reps", "Distance (m)",
              "Rep times (s)", "Rest between reps (min)", "Timing", "Start", "Fatigue 1-5", "Relay leg",
              "Conditions", "Notes", "Entered by", "Target time per rep (s)", "Effort %"]
    log = _xlsx({"Log": [header,
                         [datetime(2027, 3, 9), "EX-001", "Special endurance", None, 3, 300, "38.2, 38.9", 10,
                          "Hand", "Standing", 3, None, None, "EXAMPLE ROW, delete", "AB", None, None],
                         [datetime.combine(TODAY - timedelta(days=2), datetime.min.time()), "LC-001",
                          "Flying 30 test", None, 2, 30, "3.41, 3.38", 4, "Hand", "Flying", 2, None, None,
                          None, "AB", None, 0.95]]})
    pv = _upload(coach, "/imports/preview", "workouts", "log.xlsx", log).json()
    assert pv["sheet"] == "Log"
    res = _upload(coach, "/imports/commit", "workouts", "log.xlsx", log, mapping=json.dumps(pv["suggested"]),
                  sheet="Log").json()
    assert res["created"] == 1 and res["skipped"] == 1, res
    a = coach.get("/athletes").json()[0]
    hist = coach.get(f"/athletes/{a['id']}/history").json()
    assert hist["workouts"][0]["rep_times"] == [3.41, 3.38]
    assert hist["workouts"][0]["effort"] == 95


def test_import_requires_columns(coach):
    import json
    res = _upload(coach, "/imports/commit", "results", "r.csv", b"Name,Date\nA,2026-01-01\n",
                  mapping=json.dumps({"full_name": 0, "date": 1}))
    assert res.status_code == 422 and "event" in res.json()["detail"]


def test_seasons_split_by_xc_indoor_outdoor(coach):
    from datetime import date as D
    a = add_athlete(coach)
    for day, event, mark, venue in ((D(2025, 10, 1), "5000m", 1000, "xc"), (D(2026, 1, 20), "400m", 53.0, "indoor"),
                                    (D(2026, 3, 7), "400m", 52.8, "indoor"), (D(2026, 4, 10), "400m", 52.1, "outdoor")):
        r = coach.post(f"/athletes/{a['id']}/marks", json={"date": day.isoformat(), "event": event, "mark": mark,
                                                            "venue": venue})
        assert r.status_code == 200, r.text
    seasons = {s["name"]: s for s in coach.get(f"/athletes/{a['id']}").json()["seasons"]}
    assert {"2025 Cross Country", "2025-26 Indoor", "2026 Outdoor"} <= set(seasons)
    indoor = coach.get(f"/athletes/{a['id']}/history", params={"season_id": seasons["2025-26 Indoor"]["id"]}).json()
    assert sorted(m["mark"] for m in indoor["marks"]) == [52.8, 53.0]  # the March indoor meet stays indoor
    assert indoor["season_bests"] == {"400m": 52.8}
    assert coach.get(f"/athletes/{a['id']}").json()["current_season_id"] == seasons["2026 Outdoor"]["id"]


def test_training_export_is_deidentified_and_pooled(engine, client):
    from sqlalchemy.orm import Session

    from coach_api.training import mark_rows
    assert signup(client)["share_for_models"] is True  # new teams are in unless they opt out
    a = add_athlete(client, first_name="Unique", last_name="Surname", code="LC-77")
    client.post(f"/athletes/{a['id']}/marks", json={"date": d(3), "event": "400m", "mark": 52, "meet": "Secret Meet"})
    other = TestClient(app)
    signup(other, email="other@example.com", team="Rival HS")
    b = add_athlete(other, first_name="Other")
    other.post(f"/athletes/{b['id']}/marks", json={"date": d(3), "event": "200m", "mark": 23})
    with Session(engine) as s:
        rows = list(mark_rows(s, "k" * 32))
    assert len(rows) == 2  # both teams contribute
    text = repr(rows)
    for private in ("Unique", "Surname", "LC-77", "Secret Meet", "Test HS", "Rival HS"):
        assert private not in text
    assert other.get("/athletes").json()[0]["name"] == "Other Runner"  # rosters stay separate
    # A head coach can opt the team out.
    assert other.patch("/auth/team", json={"share_for_models": False}).json()["share_for_models"] is False
    with Session(engine) as s:
        assert len(list(mark_rows(s, "k" * 32))) == 1
    # It stays off at the next login, and only a head coach can change it.
    assert other.get("/auth/me").json()["share_for_models"] is False
    other.post("/auth/coaches", json={"name": "Asst", "email": "asst@example.com", "password": "temporary-pass",
                                      "role": "assistant"})
    asst = TestClient(app)
    asst.post("/auth/login", json={"email": "asst@example.com", "password": "temporary-pass"})
    asst.put("/auth/password", json={"current_password": "temporary-pass", "new_password": "their-own-pass"})
    assert asst.patch("/auth/team", json={"share_for_models": True}).status_code == 403

def test_health_reports_setup_problem_without_secrets(monkeypatch):
    from coach_api import main
    monkeypatch.setattr(main, "init_db", lambda: (_ for _ in ()).throw(
        RuntimeError("connection to postgres://u:hunter2secret@host failed")))
    from dataclasses import replace
    monkeypatch.setattr(main, "settings", replace(main.settings, database_url="postgres://u:hunter2secret@host:6543/db"))
    problem = main.check_setup()
    assert problem and "database" in problem and "hunter2secret" not in problem
    monkeypatch.setattr(main, "startup_problem", problem)
    c = TestClient(main.app)
    r = c.get("/health")
    assert r.status_code == 503 and "hunter2secret" not in r.text
    assert c.get("/athletes").status_code == 503


def test_init_db_is_safe_when_instances_start_together(engine):
    """Several server instances creating tables at the same moment must not fail (Postgres only)."""
    import threading

    import pytest

    from coach_api import db as dbmod
    if engine.dialect.name != "postgresql":
        pytest.skip("needs TEST_DATABASE_URL pointing at Postgres")
    dbmod.Base.metadata.drop_all(engine)
    engines = [dbmod.make_engine(engine.url.render_as_string(hide_password=False)) for _ in range(6)]
    errors = []

    def go(e):
        try:
            dbmod.init_db(e)
        except Exception as err:  # noqa: BLE001
            errors.append(err)

    threads = [threading.Thread(target=go, args=(e,)) for e in engines]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []


def test_startup_problem_clears_on_retry(monkeypatch):
    from coach_api import main
    monkeypatch.setattr(main, "startup_problem", "Could not connect to the database. boom")
    monkeypatch.setattr(main, "_last_check", 0.0)
    monkeypatch.setattr(main, "check_setup", lambda: None)
    c = TestClient(main.app)
    assert c.get("/health").json() == {"ok": True}


def test_invite_code_gates_new_teams(client, monkeypatch):
    from dataclasses import replace

    from coach_api.routers import auth as auth_router
    monkeypatch.setattr(auth_router, "settings", replace(auth_router.settings, signup_code="track-2027"))
    assert client.get("/auth/signup-info").json() == {"invite_required": True, "founding": None}
    body = {"team_name": "X HS", "name": "Coach", "email": "x@example.com", "password": "correct-horse-1"}
    assert client.post("/auth/signup", json=body).status_code == 403
    assert client.post("/auth/signup", json=body | {"invite_code": "wrong"}).status_code == 403
    assert client.post("/auth/signup", json=body | {"invite_code": " track-2027 "}).status_code == 200


def test_theme_follows_the_coach(client):
    signup(client)
    assert client.get("/auth/me").json()["theme"] is None
    r = client.put("/auth/theme", json={"accent": "#ea580c", "mode": "dark"})
    assert r.status_code == 200, r.text
    assert client.put("/auth/theme", json={"accent": "orange", "mode": "dark"}).status_code == 422
    # No color picked (Reset, or only light/dark chosen): the app shows a random one each visit.
    r = client.put("/auth/theme", json={"accent": None, "mode": "dark"})
    assert r.status_code == 200
    assert client.get("/auth/me").json()["theme"] == {"accent": None, "mode": "dark"}
    client.put("/auth/theme", json={"accent": "#ea580c", "mode": "dark"})
    # Another browser: log in fresh and the saved theme comes with the account.
    other = TestClient(app)
    other.post("/auth/login", json={"email": "head@example.com", "password": "correct-horse-1"})
    assert other.get("/auth/me").json()["theme"] == {"accent": "#ea580c", "mode": "dark"}
