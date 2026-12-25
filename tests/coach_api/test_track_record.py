"""The team's track record: the app's predictions against real results."""

from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session

from coach_api.models import Athlete, CoachPick, Mark, PredictionSnapshot

from .conftest import signup
from .test_api import add_athlete

TODAY = date(2026, 5, 20)


@pytest.fixture()
def c(coach, monkeypatch):
    monkeypatch.setattr("coach_api.coach_inputs.today_local", lambda: TODAY)
    return coach


def race(c, aid, day, event, mark, **extra):
    r = c.post(f"/athletes/{aid}/marks", json={"date": day, "event": event, "mark": mark, **extra})
    assert r.status_code == 200, r.text
    return r.json()["mark"]["id"]


def get(c, **params):
    r = c.get("/track-record", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def test_empty_team(c):
    d = get(c)
    assert d["overall"]["races"] == 0 and d["overall"]["avg_miss"] is None
    assert d["events"] == d["moments"] == d["compare"] == d["seasons"] == []
    assert d["races"] == {"latest": [], "biggest": [], "saved": []}


def test_matches_the_athlete_page_and_adds_up(c):
    a = add_athlete(c)["id"]
    for day, t in [("2026-03-20", 54.0), ("2026-04-03", 53.2), ("2026-04-17", 53.6), ("2026-05-01", 52.5)]:
        race(c, a, day, "400m", t)
    race(c, a, "2026-04-10", "400m", 51.0, kind="relay_split")
    race(c, a, "2026-04-11", "300m", 38.0)
    d = get(c)
    season = d["seasons"][0]
    h = c.get(f"/athletes/{a}/history", params={"season_id": season["id"]}).json()
    theirs = next(x for x in h["accuracy"] if x["source"] == "model" and x["event"] == "400m")
    e = d["events"][0]
    assert (e["event"], e["races"], e["avg_miss"], e["lean"]) == ("400m", theirs["races"], theirs["avg_miss"], theirs["bias"])
    assert e["races"] == 3 and d["not_predicted"] == 1  # the first race has nothing before it
    rows = d["races"]["latest"]
    assert [r["date"] for r in rows] == ["2026-05-01", "2026-04-17", "2026-04-03"]
    assert all(r["error"] == round(r["actual"] - r["predicted"], 2) for r in rows)
    assert not any(k.startswith("_") for r in rows for k in r)
    assert d["overall"]["avg_miss"] == round(sum(abs(r["error"]) for r in rows) / 3, 2)
    big = [r["miss_pct"] for r in d["races"]["biggest"]]
    assert big == sorted(big, reverse=True)


def test_moments_and_repeat_best(c):
    a = add_athlete(c)["id"]
    race(c, a, "2025-05-10", "400m", 54.0)   # nothing before it: not checked
    race(c, a, "2026-03-20", "400m", 53.5)   # opener
    race(c, a, "2026-04-03", "400m", 53.0)   # later
    race(c, a, "2026-04-10", "200m", 24.0)   # new event, predicted from the 400
    d = get(c)
    assert {m["moment"]: m["races"] for m in d["moments"]} == {"later": 1, "opener": 1, "new": 1}
    best = [x for x in d["compare"] if x["source"] == "best"]
    assert len(best) == 1  # no 200 best to repeat
    assert best[0]["event"] == "400m" and best[0]["races"] == 2 and best[0]["other_miss"] == 0.5


def test_formulas_and_locked_predictions_are_scored_on_the_same_races(c, engine):
    a = add_athlete(c)["id"]
    c.post("/formulas", json={"name": "Double", "target_event": "400m", "source_event": "200m",
                              "source_mark": "season_best", "multiplier": 2, "offset": 5})
    race(c, a, "2026-03-20", "400m", 54.0)
    race(c, a, "2026-04-01", "200m", 24.0)
    race(c, a, "2026-04-03", "400m", 53.4)
    with Session(engine) as db:
        db.add(CoachPick(athlete_id=a, event="400m", race_date=date(2026, 4, 3), mark=53.3))
        db.commit()
    got = {x["source"].split(":")[0]: x for x in get(c)["compare"] if x["event"] == "400m"}
    assert set(got) == {"best", "formula", "pick"}
    assert got["formula"]["label"] == "Double" and got["formula"]["other_miss"] == 0.4 and got["formula"]["races"] == 1
    assert got["pick"]["other_miss"] == 0.1


def test_groups_by_grade_sex_and_speed(c):
    senior = add_athlete(c, grad_year=2026)["id"]
    unknown = add_athlete(c, first_name="Ava", sex="F", grad_year=None)["id"]
    for aid, base in ((senior, 53.0), (unknown, 60.0)):
        for i, day in enumerate(["2025-04-10", "2025-04-20", "2026-04-10", "2026-04-20"]):
            race(c, aid, day, "400m", base - i / 10)
    g = get(c)["groups"]
    assert {x["group"]: x["races"] for x in g["grade"]} == {"11": 1, "12": 2}  # no grade without a graduation year
    assert {x["group"]: x["races"] for x in g["sex"]} == {"M": 3, "F": 3}
    assert g["speed"] == []  # three races in an event and sex are too few to split
    fast = [add_athlete(c, first_name=f"R{i}")["id"] for i in range(9)]
    for i, aid in enumerate(fast):
        race(c, aid, "2026-04-10", "100m", 11 + i / 5)
        race(c, aid, "2026-04-20", "100m", 11 + i / 5)
    speed = get(c, event="100m")["groups"]["speed"]
    assert [(x["group"], x["races"]) for x in speed] == [("fast", 3), ("middle", 3), ("slow", 3)]


def test_workouts_are_compared_with_race_results_alone(c):
    a = add_athlete(c)["id"]
    race(c, a, "2026-03-20", "100m", 11.60)
    race(c, a, "2026-04-03", "100m", 11.60)  # before any workout: not compared
    r = c.post(f"/athletes/{a}/workouts", json={"date": "2026-04-07", "workout_type": "Flying 30 test", "distance_m": 30,
                                                "rep_times": [2.8]})
    assert r.status_code == 200, r.text
    race(c, a, "2026-04-10", "100m", 11.40)
    got = [x for x in get(c)["compare"] if x["source"] == "no_workouts"]
    assert [(x["label"], x["event"], x["races"]) for x in got] == [("Race Results Alone", "100m", 1)]
    assert got[0]["app_miss"] < got[0]["other_miss"]  # the fast flying 30 pointed the right way


def test_filters(c):
    boy = add_athlete(c)["id"]
    girl = add_athlete(c, first_name="Ava", sex="F")["id"]
    for aid, base in ((boy, 125.0), (girl, 145.0)):
        race(c, aid, "2025-04-10", "800m", base)
        race(c, aid, "2025-05-10", "800m", base - 1)
        race(c, aid, "2026-05-01", "800m", base - 3)
    race(c, girl, "2026-05-08", "1600m", 320.0)
    assert get(c)["overall"]["races"] == 5
    assert get(c, sex="M")["overall"]["athletes"] == 1
    newest = get(c)["seasons"][0]
    assert newest["label"] == "2026 Outdoor Track"
    assert get(c, season_id=newest["id"])["overall"]["races"] == 3
    d = get(c, event="1600m")
    assert d["overall"]["races"] == 1 and [e["event"] for e in d["events"]] == ["800m", "1600m"]
    assert c.get("/track-record", params={"event": "shot"}).status_code == 422


def test_later_races_and_edits_change_the_record(c):
    """The saved replays never go stale."""
    a = add_athlete(c)["id"]
    race(c, a, "2026-04-01", "800m", 125.0)
    mid = race(c, a, "2026-04-15", "800m", 124.0)
    assert get(c)["races"]["latest"][0]["actual"] == 124.0
    before = get(c)["races"]["latest"][0]["predicted"]
    first = race(c, a, "2026-03-20", "800m", 121.0)
    assert get(c)["races"]["latest"][0]["predicted"] != before
    c.delete(f"/marks/{first}")
    assert get(c)["races"]["latest"][0]["predicted"] == before
    c.put(f"/marks/{mid}", json={"date": "2026-04-15", "event": "800m", "mark": 123.0})
    assert get(c)["races"]["latest"][0]["actual"] == 123.0


def test_saved_ahead_needs_a_prediction_from_before_race_day(c, engine):
    a = add_athlete(c)["id"]
    race(c, a, "2026-04-01", "400m", 54.0)
    m = race(c, a, "2026-05-01", "400m", 53.0)
    assert get(c)["saved_ahead"]["races"] == 0  # everything was typed in afterwards

    def snapshot(as_of, value):
        with Session(engine) as db:
            sid = db.get(Mark, m).season_id
            db.add(PredictionSnapshot(athlete_id=a, season_id=sid, as_of=as_of, trigger="test", model_version="x",
                                      created_at=datetime(as_of.year, as_of.month, as_of.day, tzinfo=timezone.utc),
                                      payload={"predictions": {"400m": [value, value - 1, value + 1]}, "own": ["400m"]}))
            db.commit()
    with Session(engine) as db:  # as if the app had been in use that spring
        db.execute(update(PredictionSnapshot).values(as_of=date(2026, 5, 2)))
        db.commit()
    snapshot(date(2026, 5, 1), 60.0)   # race day itself doesn't count
    assert get(c)["saved_ahead"]["races"] == 0
    snapshot(date(2026, 4, 28), 53.4)
    s = get(c)["saved_ahead"]
    assert (s["races"], s["avg_miss"], s["in_range_pct"]) == (1, 0.4, 100)
    listed = get(c)["races"]["saved"]  # with the time stored then, not today's
    assert [(r["predicted"], r["range_low"], r["error"]) for r in listed] == [(53.4, 52.4, -0.4)]
    with Session(engine) as db:
        db.execute(update(Mark).where(Mark.id == m).values(notes="Date estimated: x"))
        db.commit()
    d = get(c)
    assert d["saved_ahead"]["races"] == 0 and d["estimated_dates"] == 1


def test_future_races_wait_and_inactive_athletes_count(c, engine, monkeypatch):
    a = add_athlete(c)["id"]
    race(c, a, "2026-04-01", "400m", 54.0)
    race(c, a, "2026-05-01", "400m", 53.0)
    later = TODAY + timedelta(days=3)
    monkeypatch.setattr("coach_api.coach_inputs.today_local", lambda: later)  # logged on its own day
    race(c, a, later.isoformat(), "400m", 52.0)
    assert get(c)["overall"]["races"] == 2
    monkeypatch.setattr("coach_api.coach_inputs.today_local", lambda: TODAY)
    with Session(engine) as db:
        db.execute(update(Athlete).values(active=False))
        db.commit()
    assert get(c)["overall"]["races"] == 1


def test_only_the_teams_own_races(c):
    a = add_athlete(c)["id"]
    race(c, a, "2026-04-01", "400m", 54.0)
    race(c, a, "2026-05-01", "400m", 53.0)
    season = get(c)["seasons"][0]["id"]
    c.post("/auth/logout")
    signup(c, email="other@example.com", team="Other HS")
    assert get(c)["overall"]["races"] == 0
    assert c.get("/track-record", params={"season_id": season}).status_code == 404
    c.post("/auth/logout")
    assert c.get("/track-record").status_code == 401
