import random
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from coach_api import db as dbmod
from coach_api import live_models
from coach_api.main import app
from coach_api.models import Athlete, KeptTotals, Mark, ModelUpdate, Season, Team, Workout
from coach_api.team_data import delete_team
from coach_api import predictions as P
from racepred.models import hs_middle, likely_range, live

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


def test_the_range_by_speed_stays_after_a_night_of_learning(client):
    fill("A", 1)
    assert run()
    assert "likely_range" not in latest().weights
    marks = [P.MarkIn(date(2027, 4, 1), "400m", 66.0), P.MarkIn(date(2027, 4, 8), "400m", 65.5)]
    p = P.predict_all(marks, [], "M", date(2027, 4, 15))["predictions"]
    p = next(x for x in p if x["event"] == "400m")
    low, high = likely_range.adjust("400m", "M", p["prediction"], "in_season", 2, likely_range.load_weights())
    assert (p["range_low"], p["range_high"]) == pytest.approx((low, high), abs=0.02)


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


def remove(team):
    with dbmod.SessionLocal() as db:
        delete_team(db, team)
        db.commit()


def kept():
    with dbmod.SessionLocal() as db:
        return db.scalar(select(KeptTotals.totals))


def flat(x):
    if isinstance(x, dict):
        return [v for k in sorted(x) for v in flat(x[k])]
    return [v for i in x for v in flat(i)] if isinstance(x, list) else [x]


def test_a_deleted_teams_influence_stays(client):
    teams = [fill("A", 1, workouts=True), fill("Goner HS", 2, n=60, workouts=True)]
    run()
    before = latest()
    assert before.weights["hs_middle"] and before.report["workouts"]["100m"]["races"] >= 150
    for night, team in enumerate(teams, 1):  # one team, then the last one too
        remove(team)
        assert run(NOW + timedelta(days=night))
        after = latest()
        assert after.report["races"] == before.report["races"]
        for name, was in before.report["pieces"].items():
            assert after.report["pieces"][name]["races"] == was["races"] and after.report["pieces"][name]["used"] == was["used"]
        assert set(after.weights) == set(before.weights)
        for model, was in before.weights.items():
            assert flat(after.weights[model]) == pytest.approx(flat(was), abs=.0011 if model == "season_opener" else 2e-5)
    with dbmod.SessionLocal() as db:
        assert db.scalars(select(Mark)).first() is None and db.scalars(select(Workout)).first() is None
    assert "Goner" not in repr(kept()) and "Secretname" not in repr(kept())


def test_a_deleted_team_that_joins_again_counts_once(client):
    team = fill("A", 1, workouts=True)
    run()
    once = latest().report
    remove(team)
    for night in (1, 2):  # and doing it over and over doesn't add up
        team = fill("A again", 1, workouts=True)
        run(NOW + timedelta(days=night))
        assert latest().report["races"] == once["races"]
        assert latest().report["workouts"]["100m"]["races"] == once["workouts"]["100m"]["races"]
        remove(team)
    assert kept()["races"] == once["races"]


def test_nothing_is_kept_of_a_copy_an_opted_out_team_or_a_few_athletes(client):
    fill("A", 1)
    copy, out, few = fill("A copy", 1, n=30), fill("Out", 3, share=False), fill("Few", 4, n=4)
    for team in (out, copy, few):
        remove(team)
        assert kept() is None
