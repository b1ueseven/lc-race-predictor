import random
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from coach_api import db as dbmod
from coach_api import live_models
from coach_api.main import app
from coach_api.models import Athlete, Mark, ModelUpdate, Season, Team, Workout
from coach_api.team_data import delete_team
from racepred.models import hs_middle, live

NOW = datetime(2027, 7, 1, 10, tzinfo=timezone.utc)


def fill(name, seed, n=40, share=True, workouts=False, twin=None):
    """A team with a spring of 100s, 400s and 800s, unlike anyone's real results."""
    rng = random.Random(seed)
    with dbmod.SessionLocal() as db:
        team = Team(name=name, share_for_models=share)
        db.add(team)
        db.flush()
        season = Season(team_id=team.id, name="2027 Outdoor", start_date=date(2027, 3, 1), end_date=date(2027, 7, 31))
        db.add(season)
        db.flush()
        for i in range(n):
            a = Athlete(team_id=team.id, first_name=f"Kid{i}", last_name="Secretname", sex="MF"[i % 2])
            db.add(a)
            db.flush()
            t = rng.uniform(11.4, 13.5)
            for k in range(6):
                day, gain = date(2027, 3, 20) + timedelta(days=9 * k), 1 - .004 * k
                for event, base in (("100m", t), ("400m", t * 4.75), ("800m", t * 11.3)):
                    db.add(Mark(athlete_id=a.id, season_id=season.id, date=day, event=event, source="manual",
                                mark=round(base * gain * rng.gauss(1, .012), 2)))
                if workouts:
                    db.add(Workout(athlete_id=a.id, season_id=season.id, date=day - timedelta(days=3), timing="FAT",
                                   workout_type="150 time trial", distance_m=150, rep_times=[round(t * 1.43, 2)]))
        db.commit()
        return team.id


def latest():
    with dbmod.SessionLocal() as db:
        return db.scalars(select(ModelUpdate).order_by(ModelUpdate.id.desc())).first()


def run(now=NOW):
    with dbmod.SessionLocal() as db:
        return live_models.run(db, now)


def test_new_results_reach_the_models_by_themselves(client):
    fill("A", 1)
    fill("B", 2)
    r = client.get("/models/nightly")  # what the scheduler calls
    assert r.status_code == 200 and r.json() == {"ok": True}
    row = latest()
    assert row.report["races"] > 300 and row.report["teams"] == 2
    used = [k for k, v in row.report["pieces"].items() if v["used"]]
    assert used and live.label() is not None
    for name in used:  # what passed is in use, and what didn't is as shipped
        model, event, case = name.split("/")
        assert live.get(model)[event][case] != hs_middle.load_weights()[event][case]
    for name in set(row.report["pieces"]) - set(used):
        if name.startswith("hs_middle") and live.get("hs_middle"):
            _, event, case = name.split("/")
            assert live.get("hs_middle")[event][case] == hs_middle.load_weights()[event][case]
    assert "Secretname" not in repr((row.weights, row.report))


def test_only_runs_again_when_something_changed(client):
    team = fill("A", 1)
    assert run()
    assert not run(NOW + timedelta(hours=1))
    assert not run(NOW + timedelta(days=1))  # looked, nothing new
    assert latest().checked_at.day == 2
    with dbmod.SessionLocal() as db:
        db.scalars(select(Mark)).first().mark += 0.05  # a corrected time counts as new
        db.commit()
    assert run(NOW + timedelta(days=2))
    with dbmod.SessionLocal() as db:
        db.get(Team, team).share_for_models = False
        db.commit()
    assert run(NOW + timedelta(days=3))  # opted out: gone from the models
    assert latest().report["races"] == 0 and latest().weights == {}
    assert live.get("hs_middle") is None


def test_same_results_on_two_teams_count_once(client):
    fill("A", 1)
    run()
    once = latest().report["races"]
    fill("A again", 1)
    run(NOW + timedelta(days=1))
    assert latest().report["races"] == once


def test_a_worse_fit_is_not_used(client, monkeypatch):
    fill("A", 1)
    monkeypatch.setattr("racepred.learning.TOLERANCE", -1)
    run()
    assert latest().weights == {} and not any(p["used"] for p in latest().report["pieces"].values())


def test_workouts_wait_for_enough_races_then_count(client):
    fill("A", 1, n=20, workouts=True)
    run()
    few = latest().report["workouts"]["100m"]
    assert 0 < few["races"] < few["needed"] and not few["used"]
    fill("B", 2, n=60, workouts=True)
    run(NOW + timedelta(days=1))
    enough = latest().report["workouts"]["100m"]
    assert enough["races"] >= enough["needed"] and 0 <= enough["size"] <= 2


def test_learned_workout_size_changes_the_prediction(client):
    from coach_api import predictions as P
    marks = [P.MarkIn(date(2027, 4, 1), "100m", 11.60), P.MarkIn(date(2027, 4, 1), "200m", 23.6)]
    sets = [P.WorkoutIn(date(2027, 4, 10), "150 time trial", 150, [16.4], timing="FAT")]

    def get(size, ws=sets):
        live.use({"workouts": {"100m": size}} if size is not None else None, "x")
        return next(p for p in P.predict_all(marks, ws, "M", date(2027, 4, 12))["predictions"] if p["event"] == "100m")["prediction"]

    none = get(None, [])
    assert get(None) < none
    assert get(0.0) == pytest.approx(none, abs=.011)
    assert none - get(2.0) == pytest.approx(2 * (none - get(None)), abs=.021)


def test_other_servers_pick_up_the_weights(client):
    fill("A", 1)
    run()
    live.use(None)
    live_models._looked = None  # a server that has just started
    client.get("/auth/signup-info")
    client.post("/auth/login", json={"email": "x@example.com", "password": "nope-nope-nope"})
    assert live.label() == "2027-07-01"


def test_weights_from_an_older_release_are_ignored(client, monkeypatch):
    fill("A", 1)
    run()
    monkeypatch.setattr("racepred.learning.VERSION", 99)
    with dbmod.SessionLocal() as db:
        live_models.load(db)
    assert live.label() is None


def test_status_and_secret(client, monkeypatch):
    from dataclasses import replace

    from coach_api.routers import models as router

    from .conftest import signup
    assert client.get("/models/status").status_code == 401
    signup(client)
    assert client.get("/models/status").json()["checked_at"] is None
    fill("A", 1)
    run()
    got = client.get("/models/status").json()
    assert got["races"] > 0 and set(got) == {"checked_at", "updated_at", "races", "workouts"}
    monkeypatch.setattr(router, "settings", replace(router.settings, cron_secret="s" * 20))
    assert TestClient(app).get("/models/nightly").status_code == 401
    assert TestClient(app).get("/models/nightly", headers={"Authorization": "Bearer " + "s" * 20}).status_code == 200


def test_a_deleted_team_is_gone_from_the_next_night_on(client):
    kept = fill("A", 1)
    run()
    without = latest().weights
    gone = fill("Goner HS", 2)
    run(NOW + timedelta(days=1))
    row = latest()
    assert row.weights and row.weights != without
    assert "Goner" not in str((row.weights, row.report)) and "Secretname" not in str((row.weights, row.report))
    with dbmod.SessionLocal() as db:
        delete_team(db, gone)
        db.commit()
    run(NOW + timedelta(days=2))
    assert latest().weights == without
    with dbmod.SessionLocal() as db:  # the last team too: back to the shipped weights
        delete_team(db, kept)
        db.commit()
    run(NOW + timedelta(days=3))
    assert latest().weights == {} and latest().report["races"] == 0
