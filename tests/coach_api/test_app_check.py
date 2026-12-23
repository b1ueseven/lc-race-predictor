"""Problems found by walking through the whole app as a coach (December 2026)."""

import io
import json
from datetime import date, datetime, time, timedelta

import openpyxl
import pytest
from sqlalchemy import event as sa_event

from coach_api import coach_inputs as C
from coach_api.events import EVENTS, _RECORD, time_problem

from .conftest import signup
from .test_api import add_athlete


def imp(c, kind, name, content, mapping):
    r = c.post("/imports/commit", data={"kind": kind, "mapping": json.dumps(mapping)}, files={"file": (name, content)})
    assert r.status_code == 200, r.text
    return r.json()


def add_race(c, aid, day, event, mark, **kw):
    return c.post(f"/athletes/{aid}/marks", json={"date": day, "event": event, "mark": mark, **kw})


def test_every_event_has_a_record_to_check_against():
    assert set(_RECORD) == set(EVENTS)


@pytest.mark.parametrize("event,mark,ok", [
    ("800m", "2.05", False), ("800m", "2:05.4", True), ("400m", "5231", False), ("400m", "52.31", True),
    ("100m", "1.2", False), ("100m", "19.8", True), ("1600m", "4.45", False), ("5000m", "38:10", True)])
def test_impossible_times_are_refused(coach, event, mark, ok):
    aid = add_athlete(coach)["id"]
    r = add_race(coach, aid, "2026-05-01", event, mark)
    assert r.status_code == (200 if ok else 422)
    if event == "800m" and not ok:
        assert "2:05.40" in r.json()["detail"]


def test_flying_relay_splits_get_more_room():
    assert time_problem("100m", 8.7, relay=True) is None and time_problem("100m", 8.7) is not None


def test_wrong_dates_are_refused(coach):
    aid = add_athlete(coach)["id"]
    soon = (C.today_local() + timedelta(days=10)).isoformat()
    for day in (soon, "0026-05-01"):
        assert add_race(coach, aid, day, "400m", "52.31").status_code == 422
        assert coach.post(f"/athletes/{aid}/workouts", json={"date": day, "workout_type": "Tempo"}).status_code == 422


def test_reimporting_a_roster_keeps_what_the_file_leaves_out(coach):
    a = add_athlete(coach, first_name="Ava", last_name="Stone", sex="F", grad_year=2027, event_group="Sprints")
    coach.patch(f"/athletes/{a['id']}", json={"active": False})
    cols = {"first_name": 0, "last_name": 1, "sex": 2}
    r = imp(coach, "roster", "r.csv", "First,Last,Sex\nAva,Stone,Girls\n", cols)
    assert r["updated"] == 1
    got = coach.get(f"/athletes/{a['id']}").json()["athlete"]
    assert (got["grad_year"], got["event_group"], got["active"]) == (2027, "Sprints", False)
    imp(coach, "roster", "r.csv", "First,Last,Sex,Grad,Active\nAva,Stone,Girls,2028,Yes\n", {**cols, "grad_year": 3, "active": 4})
    got = coach.get(f"/athletes/{a['id']}").json()["athlete"]
    assert (got["grad_year"], got["event_group"], got["active"]) == (2028, "Sprints", True)


def test_excel_clock_times_are_read_as_race_times(coach):
    aid = add_athlete(coach, first_name="Ava", last_name="Stone")["id"]
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Name", "Date", "Event", "Time", "Venue"])
    cases = [("5K", time(18, 5), "h:mm", "xc", 1085.0), ("5K", timedelta(hours=25, minutes=10), "[h]:mm:ss", "xc", 1510.0),
             ("5K", datetime(1900, 1, 1, 1, 40), "h:mm", "xc", 1540.0), ("5K", time(0, 19, 0), "mm:ss", "xc", 1140.0),
             ("1600", time(4, 52), "h:mm", "outdoor", 292.0), ("800", time(0, 2, 5, 400000), "mm:ss.0", "outdoor", 125.4)]
    for i, (ev, t, fmt, venue, _want) in enumerate(cases):
        ws.append(["Ava Stone", date(2025, 9, 1 + i), ev, t, venue])
        ws.cell(ws.max_row, 4).number_format = fmt
    buf = io.BytesIO()
    wb.save(buf)
    r = imp(coach, "results", "x.xlsx", buf.getvalue(), {"full_name": 0, "date": 1, "event": 2, "mark": 3, "venue": 4})
    assert r["errors"] == [] and r["created"] == len(cases)
    marks = [m for s in coach.get(f"/athletes/{aid}/races").json()["seasons"] for m in s["marks"]]
    assert [m["mark"] for m in sorted(marks, key=lambda m: m["date"])] == [c[4] for c in cases]


def test_results_import_reports_bad_rows_and_skips_repeats(coach):
    add_athlete(coach, first_name="Ava", last_name="Stone")
    text = "Name,Date,Event,Time\nAva Stone,5/1/2026,800,2.05\nAva Stone,5/1/2026,800,2:05.40\nAva Stone,5/1/2026,800,2:05.40\n"
    cols = {"full_name": 0, "date": 1, "event": 2, "mark": 3}
    r = imp(coach, "results", "r.csv", text, cols)
    assert (r["created"], r["skipped"], r["error_count"]) == (1, 1, 1) and r["errors"][0]["row"] == 2
    assert imp(coach, "results", "r.csv", text, cols)["created"] == 0


def test_a_big_import_takes_few_database_trips(coach, engine):
    for i in range(12):
        add_athlete(coach, first_name=f"A{i}", last_name="Stone")
    rows = "".join(f"A{i} Stone,{m}/{d}/2026,400,{52 + i}.{d}{m}\n" for i in range(12) for m in (3, 4, 5) for d in (10, 20))
    seen = []
    listener = lambda *a: seen.append(a[2])  # noqa: E731
    sa_event.listen(engine, "before_cursor_execute", listener)
    try:
        r = imp(coach, "results", "r.csv", "Name,Date,Event,Time\n" + rows,
                {"full_name": 0, "date": 1, "event": 2, "mark": 3})
    finally:
        sa_event.remove(engine, "before_cursor_execute", listener)
    assert r["created"] == 72 and sum(q.startswith("SELECT") for q in seen) < 20  # not several per row


def test_a_removed_coach_can_be_added_back_with_a_new_password(coach):
    body = {"name": "Asst", "email": "asst@example.com", "password": "temp-password-1"}
    cid = coach.post("/auth/coaches", json=body).json()["id"]
    coach.delete(f"/auth/coaches/{cid}")
    assert coach.post("/auth/coaches", json={**body, "password": "temp-password-2"}).status_code == 200
    head = dict(coach.cookies)
    assert coach.post("/auth/login", json={**body, "password": "temp-password-1"}).status_code == 401
    assert coach.post("/auth/login", json={**body, "password": "temp-password-2"}).status_code == 200
    coach.cookies.update(head)


def test_an_account_from_another_team_cannot_be_added(client):
    signup(client, "rival@example.com", "Rival HS")
    signup(client, "head@example.com", "Test HS")
    r = client.post("/auth/coaches", json={"name": "R", "email": "rival@example.com", "password": "temp-password-1"})
    assert r.status_code == 409 and "another team" in r.json()["detail"]
    assert client.post("/auth/login", json={"email": "rival@example.com", "password": "correct-horse-1"}).status_code == 200


def test_roster_and_home_match_the_athlete_page_as_time_passes(coach, monkeypatch):
    monkeypatch.setattr(C, "today_local", lambda: date(2026, 5, 20))
    aid = add_athlete(coach)["id"]
    for day, t in (("2026-04-10", 128.0), ("2026-05-01", 126.0), ("2026-05-15", 125.0)):
        add_race(coach, aid, day, "800m", t)
    before = coach.get("/athletes").json()[0]["summary"]["predictions"]["800m"][0]
    monkeypatch.setattr(C, "today_local", lambda: date(2026, 9, 1))
    row = coach.get("/athletes").json()[0]["summary"]["predictions"]["800m"][0]
    page = {p["event"]: p["prediction"] for p in coach.get(f"/athletes/{aid}/predictions").json()["predictions"]}
    assert row == page["800m"] != before
    for r in coach.get("/team/home").json()["closest_pr"]:
        assert r["predicted"] == page[r["event"]]


def test_hand_times_do_not_pass_for_faster_automatic_times(coach, monkeypatch):
    monkeypatch.setattr(C, "today_local", lambda: date(2026, 5, 20))
    aid = add_athlete(coach)["id"]
    add_race(coach, aid, "2026-04-10", "100m", 11.35)
    add_race(coach, aid, "2026-04-20", "100m", 11.2, hand_timed=True)  # 11.44 automatic
    coach.post("/team/standards", json={"name": "District", "event": "100m", "mark": 11.30})
    assert coach.get("/athletes").json()[0]["season_bests"]["100m"] == 11.35
    assert coach.get(f"/athletes/{aid}/history").json()["season_bests"]["100m"] == 11.35
    home = coach.get("/team/home").json()
    assert home["standards"][0]["met"] == []
    assert all(r["pr"] == 11.35 for r in home["closest_pr"] if r["event"] == "100m")


def test_early_december_mileage_is_cross_country(coach):
    aid = add_athlete(coach)["id"]
    coach.put(f"/athletes/{aid}/mileage", json={"week_start": "2025-12-01", "miles": 30})
    ids = {k: coach.post("/seasons", json={"kind": k, "year": 2025}).json()["id"] for k in ("xc", "indoor")}
    got = {k: len(coach.get(f"/athletes/{aid}/history?season_id={i}").json()["mileage"]) for k, i in ids.items()}
    assert got == {"xc": 1, "indoor": 0}


def test_blank_required_fields_are_a_clear_error(coach):
    aid = add_athlete(coach)["id"]
    for body in ({"first_name": None}, {"active": None}, {"sex": None}):
        assert coach.patch(f"/athletes/{aid}", json=body).status_code == 422
