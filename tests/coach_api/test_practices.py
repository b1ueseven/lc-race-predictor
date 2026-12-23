"""Logging one workout for many athletes at once."""

from datetime import timedelta

from coach_api import coach_inputs as C
from tests.coach_api.conftest import signup

PID = "0123456789abcdef"


def add(c, first, last="Runner", sex="M"):
    return c.post("/athletes", json={"first_name": first, "last_name": last, "sex": sex}).json()["id"]


def body(*runners, **kw):
    return {"date": C.today_local().isoformat(), "workout_type": "Special endurance", "description": "3x300",
            "timing": "Hand", "athletes": [{"athlete_id": a, "sets": sets} for a, sets in runners], **kw}


def times(*reps, distance=300):
    return [{"distance_m": distance, "rep_times": list(reps)}]


def workouts(c, athlete):
    return c.get(f"/athletes/{athlete}/export").json()["workouts"]


def test_one_save_logs_everyone_and_moves_predictions(coach):
    a, b = add(coach, "Ann"), add(coach, "Bo")
    today = C.today_local().isoformat()
    for i in (a, b):
        coach.post(f"/athletes/{i}/marks", json={"date": today, "event": "400m", "mark": 52.0})

    def predicted(i):
        return next(p["prediction"] for p in coach.get(f"/athletes/{i}/predictions").json()["predictions"]
                    if p["event"] == "400m")
    before = predicted(a)
    r = coach.put(f"/practices/{PID}", json=body((a, times(36.0, 36.4)), (b, times(38.2)), effort=95))
    assert r.status_code == 200 and r.json()["athletes"] == 2
    assert [w["rep_times"] for w in workouts(coach, a)] == [[36.0, 36.4]]
    assert workouts(coach, b)[0]["effort"] == 95
    assert predicted(a) < before


def test_sending_it_again_replaces_it(coach):
    a, b = add(coach, "Ann"), add(coach, "Bo")
    first = body((a, times(38.2)), (b, times(39.0)))
    coach.put(f"/practices/{PID}", json=first)
    coach.put(f"/practices/{PID}", json=first)  # a retry after a lost connection
    assert len(workouts(coach, a)) == 1
    coach.put(f"/practices/{PID}", json=body((a, times(37.9))))  # a fix that also takes Bo out
    assert [w["rep_times"] for w in workouts(coach, a)] == [[37.9]]
    assert workouts(coach, b) == []


def test_recent_practices_hold_what_repeat_and_fix_need(coach):
    a = add(coach, "Ann")
    sets = times(38.2) + times(18.1, 18.0, distance=150)
    coach.put(f"/practices/{PID}", json=body((a, sets), description="300 + 2x150", rest_min=8, notes="Windy"))
    coach.post(f"/athletes/{a}/workouts", json={"date": C.today_local().isoformat(), "workout_type": "Tempo"})
    page = coach.get("/practices").json()
    assert [x["name"] for x in page["athletes"]] == ["Ann Runner"]
    [p] = page["recent"]  # workouts logged on the athlete's page aren't practices
    assert (p["id"], p["description"], p["rest_min"], p["notes"]) == (PID, "300 + 2x150", 8, "Windy")
    assert [(s["distance_m"], s["rep_times"]) for s in p["sets"]] == [(300, [38.2]), (150, [18.1, 18.0])]


def test_newest_practices_first_and_only_a_few(coach):
    a = add(coach, "Ann")
    for n in range(10):
        day = (C.today_local() - timedelta(days=n)).isoformat()
        coach.put(f"/practices/{n:016x}", json=body((a, times(38.2)), date=day))
    recent = coach.get("/practices").json()["recent"]
    assert len(recent) == 8 and recent[0]["date"] == C.today_local().isoformat()


def test_undo(coach):
    a = add(coach, "Ann")
    coach.put(f"/practices/{PID}", json=body((a, times(38.2))))
    assert coach.delete(f"/practices/{PID}").status_code == 200
    assert workouts(coach, a) == []
    assert coach.delete(f"/practices/{PID}").status_code == 404


def test_no_times_is_fine_but_bad_ones_are_not(coach):
    a = add(coach, "Ann")
    ok = body((a, [{}]), workout_type="Tempo", description="20 min tempo")
    assert coach.put(f"/practices/{PID}", json=ok).status_code == 200
    late = (C.today_local() + timedelta(days=9)).isoformat()
    for bad in (body((a, times(-1))), body((a, times(38)), (a, times(39))), body((a, times(38)), date=late), body()):
        assert coach.put(f"/practices/{PID}", json=bad).status_code == 422
    assert coach.put("/practices/nope", json=ok).status_code == 422
    assert workouts(coach, a)[0]["workout_type"] == "Tempo"


def test_teams_cannot_touch_each_other(client):
    signup(client)
    a = add(client, "Ann")
    client.put(f"/practices/{PID}", json=body((a, times(38.2))))
    client.post("/auth/logout")
    signup(client, email="other@example.com", team="Other HS")
    mine = add(client, "Zed")
    assert client.put(f"/practices/{PID}", json=body((a, times(30.0)))).status_code == 404
    assert client.delete(f"/practices/{PID}").status_code == 404
    assert client.get("/practices").json()["recent"] == []
    # Even with the same id, another team's rows are left alone.
    assert client.put(f"/practices/{PID}", json=body((mine, times(40.0)))).status_code == 200
    client.post("/auth/logout")
    client.post("/auth/login", json={"email": "head@example.com", "password": "correct-horse-1"})
    assert [w["rep_times"] for w in workouts(client, a)] == [[38.2]]
