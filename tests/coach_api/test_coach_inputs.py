"""Coach formulas and locked coach picks, shown beside the app's model."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from coach_api import coach_inputs as C
from coach_api.main import app

from .conftest import signup
from .test_api import add_athlete, d


def today():
    return C.today_local()


def iso(days_from_today):
    return (today() + timedelta(days=days_from_today)).isoformat()


def test_formula_crud_and_validation(coach):
    r = coach.post("/formulas", json={"target_event": "400m", "source_event": "200m", "source_mark": "season_best",
                                      "multiplier": 2, "offset": "4.5"})
    assert r.status_code == 200, r.text
    f = r.json()
    assert f["name"] == "400m from 200m season best"
    assert f["formula"] == "200m season best × 2 + 4.50"
    assert f["sex"] is None
    r = coach.put(f"/formulas/{f['id']}", json={**f, "offset": "-0.3", "sex": "Girls", "name": "Girls 400"})
    assert r.json()["offset"] == -0.3 and r.json()["sex"] == "F" and r.json()["name"] == "Girls 400"
    assert coach.post("/formulas", json={"target_event": "400m", "source_event": "nope"}).status_code == 422
    assert coach.post("/formulas", json={"target_event": "400m", "source_event": "200m",
                                         "multiplier": 0}).status_code == 422
    assert coach.post("/formulas", json={"target_event": "400m", "source_event": "200m",
                                         "source_mark": "best guess"}).status_code == 422
    assert len(coach.get("/formulas").json()) == 1
    assert coach.delete(f"/formulas/{f['id']}").json() == {"ok": True}
    assert coach.get("/formulas").json() == []


def test_formulas_are_team_only(coach):
    f = coach.post("/formulas", json={"target_event": "400m", "source_event": "200m", "multiplier": 2}).json()
    other = TestClient(app)
    signup(other, email="other@example.com", team="Rival HS")
    assert other.get("/formulas").json() == []
    assert other.delete(f"/formulas/{f['id']}").status_code == 404
    assert other.put(f"/formulas/{f['id']}", json={"target_event": "400m", "source_event": "200m"}).status_code == 404


def test_formula_uses_chosen_mark_and_never_changes_the_model(coach):
    a = add_athlete(coach)
    before = coach.get(f"/athletes/{a['id']}/predictions").json()
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(3), "event": "200m", "mark": 23.4})
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(1), "event": "200m", "mark": 23.8})
    model = coach.get(f"/athletes/{a['id']}/predictions").json()
    for which, src in (("pr", 23.4), ("recent", 23.8)):
        coach.post("/formulas", json={"target_event": "400m", "source_event": "200m", "source_mark": which,
                                      "multiplier": 2, "offset": 4.5})
    coach.post("/formulas", json={"target_event": "400m", "source_event": "200m", "multiplier": 2, "sex": "Girls"})
    view = coach.get(f"/athletes/{a['id']}/coach").json()
    got = {r["source"]["which"]: r["predicted"] for r in view["formulas"] if r["source"]}
    assert got["pr"] == 51.3 and got["recent"] == 52.1
    assert len(view["formulas"]) == 2  # the girls-only formula doesn't apply to a boy
    # The model is untouched by coach formulas.
    assert coach.get(f"/athletes/{a['id']}/predictions").json()["predictions"] == model["predictions"]
    assert before["predictions"] == []


def test_formula_without_source_race_says_so(coach):
    a = add_athlete(coach)
    coach.post("/formulas", json={"target_event": "800m", "source_event": "400m", "source_mark": "pr",
                                  "multiplier": 2, "offset": 9})
    row = coach.get(f"/athletes/{a['id']}/coach").json()["formulas"][0]
    assert row["predicted"] is None and "No 400m race" in row["missing"]


def test_pick_is_timestamped_and_locks_when_result_logged(coach):
    a = add_athlete(coach)
    r = coach.post(f"/athletes/{a['id']}/picks", json={"event": "400m", "race_date": iso(0), "mark": "51.50",
                                                         "meet": "League meet"})
    assert r.status_code == 200, r.text
    pick = r.json()
    assert pick["created_at"] and pick["entered_by"] == "Head Coach" and not pick["locked"]
    # Editable before the race.
    r = coach.put(f"/picks/{pick['id']}", json={"event": "400m", "race_date": iso(0), "mark": 51.2})
    assert r.status_code == 200 and r.json()["mark"] == 51.2
    assert coach.post(f"/athletes/{a['id']}/picks",
                      json={"event": "400m", "race_date": iso(0), "mark": 50}).status_code == 409
    # The race happens: the pick locks and shows how close it was.
    coach.post(f"/athletes/{a['id']}/marks", json={"date": iso(0), "event": "400m", "mark": 51.0})
    view = coach.get(f"/athletes/{a['id']}/coach").json()["picks"][0]
    assert view["locked"] and view["result"] == 51.0 and view["error"] == -0.2
    assert coach.put(f"/picks/{pick['id']}", json={"event": "400m", "race_date": iso(0), "mark": 51.0}).status_code == 409
    assert coach.delete(f"/picks/{pick['id']}").status_code == 409


def test_pick_must_be_for_an_upcoming_race(coach):
    a = add_athlete(coach)
    assert coach.post(f"/athletes/{a['id']}/picks",
                      json={"event": "400m", "race_date": iso(-1), "mark": 51}).status_code == 422
    p = coach.post(f"/athletes/{a['id']}/picks", json={"event": "800m", "race_date": iso(7), "mark": "2:01.5"}).json()
    assert p["mark"] == 121.5 and not p["locked"]
    assert coach.delete(f"/picks/{p['id']}").json() == {"ok": True}


def test_pick_locks_after_race_day():
    class Pick:
        event, race_date = "400m", date(2027, 4, 10)
    assert not C.pick_locked(Pick, [], today=date(2027, 4, 10))
    assert C.pick_locked(Pick, [], today=date(2027, 4, 11))


def test_picks_are_team_only(coach):
    a = add_athlete(coach)
    p = coach.post(f"/athletes/{a['id']}/picks", json={"event": "400m", "race_date": iso(3), "mark": 51}).json()
    other = TestClient(app)
    signup(other, email="other@example.com", team="Rival HS")
    assert other.get(f"/athletes/{a['id']}/coach").status_code == 404
    assert other.delete(f"/picks/{p['id']}").status_code == 404
    assert other.post(f"/athletes/{a['id']}/picks", json={"event": "400m", "race_date": iso(3),
                                                          "mark": 51}).status_code == 404


def test_replay_scores_model_formulas_and_picks(coach, monkeypatch):
    a = add_athlete(coach)
    coach.post("/formulas", json={"name": "Coach 400", "target_event": "400m", "source_event": "200m",
                                  "source_mark": "pr", "multiplier": 2, "offset": 4.5})
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(40), "event": "200m", "mark": 23.5})
    coach.post(f"/athletes/{a['id']}/marks", json={"date": d(30), "event": "400m", "mark": 52.4})
    # A pick made before the next race (pretend "today" was then).
    race_day = today() - timedelta(days=10)
    monkeypatch.setattr(C, "today_local", lambda: race_day - timedelta(days=2))
    r = coach.post(f"/athletes/{a['id']}/picks", json={"event": "400m", "race_date": race_day.isoformat(),
                                                         "mark": 51.8})
    assert r.status_code == 200, r.text
    monkeypatch.undo()
    coach.post(f"/athletes/{a['id']}/marks", json={"date": race_day.isoformat(), "event": "400m", "mark": 51.6})
    hist = coach.get(f"/athletes/{a['id']}/history").json()
    rows = {r["date"]: r for r in hist["timeline"]}
    first, second = rows[d(30)], rows[race_day.isoformat()]
    assert first["formulas"][0]["predicted"] == 51.5 and first["pick"] is None
    assert first["formulas"][0]["error"] == 0.9
    assert second["pick"]["predicted"] == 51.8 and second["pick"]["error"] == -0.2
    assert second["predicted"] is not None
    acc = {x["source"]: x for x in hist["accuracy"] if x["event"] == "400m"}
    assert set(acc) >= {"model", "pick"} and any(k.startswith("formula:") for k in acc)
    assert acc["pick"]["races"] == 1 and acc["pick"]["avg_miss"] == 0.2
    f_acc = next(v for k, v in acc.items() if k.startswith("formula:"))
    assert f_acc["label"] == "Coach 400" and f_acc["races"] == 2
    assert f_acc["avg_miss"] == round((0.9 + 0.1) / 2, 2) and f_acc["bias"] == round((0.9 + 0.1) / 2, 2)
    assert sum(v["closest"] for v in acc.values()) >= 2
    # Picks travel with the athlete's data export and go when the athlete is deleted.
    assert len(coach.get(f"/athletes/{a['id']}/export").json()["coach_picks"]) == 1
    coach.delete(f"/athletes/{a['id']}")
    assert coach.get(f"/athletes/{a['id']}/coach").status_code == 404
