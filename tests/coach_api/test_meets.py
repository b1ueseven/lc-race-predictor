"""Meet planner: entries with predicted times, relay legs from predictions."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

from coach_api import coach_inputs as C
from coach_api.main import app

from .conftest import signup
from .test_api import add_athlete


def iso(days_from_today):
    return (C.today_local() + timedelta(days=days_from_today)).isoformat()


def runner(c, first, sex="Boys", **marks):
    a = add_athlete(c, first_name=first, sex=sex)
    for i, (event, times) in enumerate(marks.items()):
        for j, t in enumerate(times if isinstance(times, list) else [times]):
            r = c.post(f"/athletes/{a['id']}/marks",
                       json={"date": iso(-10 - 7 * j - i), "event": event.replace("e", "") + "m", "mark": t})
            assert r.status_code == 200, r.text
    return a


def meet(c, days=7, **kw):
    r = c.post("/meets", json={"name": "League Meet", "date": iso(days), "venue": "outdoor"} | kw)
    assert r.status_code == 200, r.text
    return r.json()


def test_meet_crud_and_team_only(coach):
    m = meet(coach)
    assert coach.get("/meets").json()["meets"][0]["name"] == "League Meet"
    r = coach.put(f"/meets/{m['id']}", json={"name": "Districts", "date": iso(10), "venue": "outdoor",
                                             "championship": True})
    assert r.json()["championship"] is True
    assert coach.post("/meets", json={"name": "X", "date": iso(1), "venue": "xc"}).status_code == 422

    other = TestClient(app)
    signup(other, email="other@example.com", team="Other HS")
    assert other.get(f"/meets/{m['id']}").status_code == 404
    assert other.get("/meets").json()["meets"] == []
    a = add_athlete(other, first_name="Theirs")
    r = coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]})
    assert r.status_code == 404

    assert coach.delete(f"/meets/{m['id']}").status_code == 200
    assert coach.get("/meets").json()["meets"] == []


def test_entries_get_predicted_times_ranked(coach):
    fast = runner(coach, "Fast", e200=22.4, e400=[50.1, 50.6])
    slow = runner(coach, "Slow", e200=24.5, e400=[55.0, 55.4])
    none = add_athlete(coach, first_name="New")
    m = meet(coach)

    cands = coach.get(f"/meets/{m['id']}/candidates", params={"event": "400m", "sex": "M"}).json()
    assert [c["name"].split()[0] for c in cands] == ["Fast", "Slow", "New"]
    assert cands[0]["predicted"] < cands[1]["predicted"] and cands[2]["predicted"] is None

    r = coach.post(f"/meets/{m['id']}/entries",
                   json={"event": "400m", "athlete_ids": [slow["id"], fast["id"], none["id"], fast["id"]]})
    assert r.json()["added"] == 3
    assert coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [fast["id"]]}).json()["added"] == 0

    plan = coach.get(f"/meets/{m['id']}").json()
    rows = plan["entries"]
    assert [r["name"].split()[0] for r in rows] == ["Fast", "Slow", "New"]
    assert rows[0]["range_low"] <= rows[0]["predicted"] <= rows[0]["range_high"]
    assert rows[0]["season_best"] == 50.1 and rows[0]["prediction_type"] == "Current Fitness"
    assert rows[0]["events_at_meet"] == 1 and rows[0]["result"] is None
    assert plan["upcoming"] is True and plan["as_of"] == C.today_local().isoformat()

    # Hurdles has no model: the season best stands in, nothing is predicted.
    coach.post(f"/athletes/{slow['id']}/marks", json={"date": iso(-3), "event": "300mH", "mark": 44.0})
    coach.post(f"/meets/{m['id']}/entries", json={"event": "300mH", "athlete_ids": [slow["id"]]})
    h = [r for r in coach.get(f"/meets/{m['id']}").json()["entries"] if r["event"] == "300mH"][0]
    assert h["predicted"] is None and h["season_best"] == 44.0

    entry_id = rows[2]["id"]
    assert coach.delete(f"/meets/{m['id']}/entries/{entry_id}").status_code == 200
    assert len(coach.get(f"/meets/{m['id']}").json()["entries"]) == 3


def test_championship_meet_uses_tapered_predictions(coach):
    a = runner(coach, "Fast", e200=22.4, e400=[50.1, 50.6])
    m = meet(coach, championship=True)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]})
    row = coach.get(f"/meets/{m['id']}").json()["entries"][0]
    assert row["prediction_type"] == "Championship/Tapered"


def test_past_meet_predicts_from_before_and_shows_result(coach):
    a = runner(coach, "Fast", e200=22.4, e400=[50.1, 50.6])
    m = meet(coach, days=-2)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]})
    before = coach.get(f"/meets/{m['id']}").json()["entries"][0]["predicted"]
    coach.post(f"/athletes/{a['id']}/marks", json={"date": iso(-2), "event": "400m", "mark": 49.0})
    plan = coach.get(f"/meets/{m['id']}").json()
    row = plan["entries"][0]
    assert plan["upcoming"] is False and plan["as_of"] == iso(-3)
    assert row["predicted"] == before  # the meet's own result never changes its prediction
    assert row["result"] == 49.0 and row["error"] == round(49.0 - before, 2)
    assert row["season_best"] == 50.1  # season best going into the meet
    assert row["pr"] is True  # faster than every earlier race


def test_pr_flag_needs_an_earlier_slower_race(coach):
    slower = runner(coach, "Slower", e400=[50.1, 50.6])
    debut = runner(coach, "Debut")
    m = meet(coach, days=-2)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [slower["id"], debut["id"]]})
    assert [r["pr"] for r in coach.get(f"/meets/{m['id']}").json()["entries"]] == [False, False]  # no results yet
    for a, mark in ((slower, 50.4), (debut, 55.0)):
        coach.post(f"/athletes/{a['id']}/marks", json={"date": iso(-2), "event": "400m", "mark": mark})
    rows = coach.get(f"/meets/{m['id']}").json()["entries"]
    assert all(r["result"] is not None and r["pr"] is False for r in rows)


def test_pick_for_meet_day_shows_on_entry(coach):
    a = runner(coach, "Fast", e400=[50.1, 50.6])
    m = meet(coach, days=3)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]})
    coach.post(f"/athletes/{a['id']}/picks", json={"event": "400m", "race_date": iso(3), "mark": "49.90"})
    row = coach.get(f"/meets/{m['id']}").json()["entries"][0]
    assert row["pick"]["mark"] == 49.9 and row["pick"]["locked"] is False


def test_relay_fill_fastest_and_estimate(coach):
    boys = [runner(coach, f"B{i}", e100=11.0 + 0.2 * i, e200=22.5 + 0.4 * i) for i in range(6)]
    girl = runner(coach, "G0", sex="Girls", e100=12.0)
    m = meet(coach)
    rid = coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x100", "sex": "Boys", "squad": "A"}).json()["id"]
    legs = coach.post(f"/meets/{m['id']}/relays/{rid}/fill").json()["legs"]
    assert legs == [b["id"] for b in boys[:4]]

    team = coach.get(f"/meets/{m['id']}").json()["relay_teams"][0]
    assert team["running_start"] == 0.7 and team["leg_event"] == "100m"
    est = team["legs"][0]["predicted"] + sum(l["predicted"] - 0.7 for l in team["legs"][1:])
    assert team["estimate"] == round(est, 2)

    # B squad skips the A squad's runners; a girl can't run a boys leg; no repeats.
    rb = coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x100", "sex": "M", "squad": "B"}).json()["id"]
    legs_b = coach.post(f"/meets/{m['id']}/relays/{rb}/fill").json()["legs"]
    assert legs_b == [boys[4]["id"], boys[5]["id"], None, None]
    assert coach.get(f"/meets/{m['id']}").json()["relay_teams"][1]["estimate"] is None
    assert coach.patch(f"/meets/{m['id']}/relays/{rid}", json={"legs": [girl["id"]]}).status_code == 422
    assert coach.patch(f"/meets/{m['id']}/relays/{rid}",
                       json={"legs": [boys[0]["id"], boys[0]["id"]]}).status_code == 422

    # Coach reorders and changes the running start.
    new = [boys[3]["id"], boys[1]["id"], boys[2]["id"], boys[0]["id"]]
    assert coach.patch(f"/meets/{m['id']}/relays/{rid}", json={"legs": new, "running_start": 0.0}).status_code == 200
    team = coach.get(f"/meets/{m['id']}").json()["relay_teams"][0]
    assert [l["athlete_id"] for l in team["legs"]] == new
    assert team["estimate"] == round(sum(l["predicted"] for l in team["legs"]), 2)

    # Skip athletes on other relays: a 4x200 fill avoids the 4x100 runners.
    r2 = coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x200", "sex": "M"}).json()["id"]
    legs2 = coach.post(f"/meets/{m['id']}/relays/{r2}/fill", params={"skip_other_relays": True}).json()["legs"]
    assert legs2 == [None] * 4  # everyone with a 200 is already on a 4x100
    legs2 = coach.post(f"/meets/{m['id']}/relays/{r2}/fill").json()["legs"]
    assert legs2 == [b["id"] for b in boys[:4]]
    counts = {l["athlete_id"]: l["events_at_meet"] for t in coach.get(f"/meets/{m['id']}").json()["relay_teams"]
              for l in t["legs"] if l}
    assert counts[boys[0]["id"]] == 2

    assert coach.delete(f"/meets/{m['id']}/relays/{r2}").status_code == 200


def test_4x800_default_adds_time(coach):
    a = runner(coach, "Miler", e800=[125.0])
    m = meet(coach)
    rid = coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x800", "sex": "M"}).json()["id"]
    coach.patch(f"/meets/{m['id']}/relays/{rid}", json={"legs": [None, a["id"]]})
    leg = coach.get(f"/meets/{m['id']}").json()["relay_teams"][0]["legs"][1]
    assert leg["leg_estimate"] == round(leg["predicted"] + 1.0, 2)
    assert coach.patch(f"/meets/{m['id']}/relays/{rid}", json={"running_start": -11}).status_code == 422


def test_relay_split_shown_for_leg(coach):
    a = runner(coach, "Split", e400=[50.5])
    coach.post(f"/athletes/{a['id']}/marks", json={"date": iso(-4), "event": "400m", "mark": 49.8, "kind": "relay_split"})
    m = meet(coach)
    rid = coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x400", "sex": "M"}).json()["id"]
    coach.patch(f"/meets/{m['id']}/relays/{rid}", json={"legs": [a["id"], None, None, None]})
    leg = coach.get(f"/meets/{m['id']}").json()["relay_teams"][0]["legs"][0]
    assert leg["last_split"]["mark"] == 49.8 and leg["leg_estimate"] == leg["predicted"]


def test_deleting_athlete_clears_entries_and_legs(coach):
    a = runner(coach, "Gone", e400=[50.5])
    m = meet(coach)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [a["id"]]})
    rid = coach.post(f"/meets/{m['id']}/relays", json={"relay": "4x400", "sex": "M"}).json()["id"]
    coach.patch(f"/meets/{m['id']}/relays/{rid}", json={"legs": [a["id"]]})
    assert coach.delete(f"/athletes/{a['id']}").status_code == 200
    plan = coach.get(f"/meets/{m['id']}").json()
    assert plan["entries"] == [] and plan["relay_teams"][0]["legs"] == [None] * 4


def test_event_limit_warns_and_fill_passes_over(coach):
    boys = [runner(coach, f"B{i}", e100=11.0 + 0.2 * i, e200=22.5 + 0.4 * i) for i in range(6)]
    m = meet(coach)
    url = f"/meets/{m['id']}"
    star = boys[0]["id"]
    for ev in ("100m", "200m", "400m", "800m"):
        assert coach.post(f"{url}/entries", json={"event": ev, "athlete_ids": [star]}).status_code == 200
    plan = coach.get(url).json()
    assert plan["event_limit"] == 4 and plan["over_limit"] == []  # at the limit is fine

    # Filling a relay leaves out the athlete who already has four events, and says who.
    rid = coach.post(f"{url}/relays", json={"relay": "4x100", "sex": "M"}).json()["id"]
    got = coach.post(f"{url}/relays/{rid}/fill").json()
    assert got["legs"] == [b["id"] for b in boys[1:5]]
    assert got["at_limit"] == [boys[0]["first_name"] + " " + boys[0]["last_name"]]

    # The coach can still choose to go over; it warns with the events.
    coach.patch(f"{url}/relays/{rid}", json={"legs": [star]})
    over = coach.get(url).json()["over_limit"]
    assert [(o["athlete_id"], o["events"]) for o in over] == [(star, ["100m", "200m", "400m", "800m", "4x100 A"])]
    coach.patch(f"{url}/relays/{rid}", json={"legs": []})

    assert coach.put("/event-limit", json={"event_limit": 3}).json()["event_limit"] == 3
    assert [o["athlete_id"] for o in coach.get(url).json()["over_limit"]] == [star]
    assert coach.put("/event-limit", json={"event_limit": None}).status_code == 200
    plan = coach.get(url).json()
    assert plan["event_limit"] is None and plan["over_limit"] == []
    assert coach.post(f"{url}/relays/{rid}/fill").json()["legs"][0] == star
    assert coach.put("/event-limit", json={"event_limit": 0}).status_code == 422

    other = TestClient(app)
    signup(other, email="other@example.com", team="Other HS")
    assert other.get(f"/meets/{meet(other)['id']}").json()["event_limit"] == 4  # each team has its own


def test_refill_ignores_the_relay_being_filled(coach):
    boys = [runner(coach, f"B{i}", e100=11.0 + 0.2 * i) for i in range(5)]
    m = meet(coach)
    url = f"/meets/{m['id']}"
    for ev in ("200m", "400m", "800m"):
        coach.post(f"{url}/entries", json={"event": ev, "athlete_ids": [boys[0]["id"]]})
    rid = coach.post(f"{url}/relays", json={"relay": "4x100", "sex": "M"}).json()["id"]
    for _ in range(2):  # the relay is the fourth event both times
        got = coach.post(f"{url}/relays/{rid}/fill").json()
        assert got["legs"][0] == boys[0]["id"] and got["at_limit"] == []
