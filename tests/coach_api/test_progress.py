"""Progress charts: races per event across seasons, season bests and the model's range."""

from datetime import date, timedelta

from .test_api import add_athlete

TODAY = date.today()


def d(days_ago):
    return (TODAY - timedelta(days=days_ago)).isoformat()


def test_progress_by_event_and_season(coach):
    a = add_athlete(coach)
    aid = a["id"]
    for days, mark in [(420, 55.0), (400, 54.2), (60, 53.1), (40, 52.4)]:
        coach.post(f"/athletes/{aid}/marks", json={"date": d(days), "event": "400m", "mark": mark})
    coach.post(f"/athletes/{aid}/marks", json={"date": d(45), "event": "200m", "mark": 24.1, "hand_timed": True})
    coach.post(f"/athletes/{aid}/marks", json={"date": d(30), "event": "400m", "mark": 51.0, "kind": "relay_split"})
    coach.post(f"/athletes/{aid}/marks", json={"date": d(70), "event": "5000m", "mark": "18:30", "venue": "xc"})

    r = coach.get(f"/athletes/{aid}/progress")
    assert r.status_code == 200, r.text
    body = r.json()
    events = {e["event"]: e for e in body["events"]}
    assert body["events"][0]["event"] == "400m"  # modelled events first, most races first
    assert set(events) == {"400m", "200m", "xc:5000m"}

    e400 = events["400m"]
    assert [p["time"] for p in e400["points"]] == [55.0, 54.2, 53.1, 52.4]  # relay split left out
    assert [s["best"] for s in e400["seasons"]] == [54.2, 52.4]
    assert e400["seasons"][0]["change"] is None and e400["seasons"][1]["change"] == -1.8
    assert e400["seasons"][1]["label"]
    # The range is what the model said going into each later race day, never using that day's race.
    assert e400["band"] and e400["band"][0]["date"] > d(420)
    assert all(b["low"] <= b["predicted"] <= b["high"] for b in e400["band"])
    assert e400["now"] and e400["now"]["low"] <= e400["now"]["predicted"] <= e400["now"]["high"]

    e200 = events["200m"]
    assert e200["points"][0]["mark"] == 24.1 and e200["points"][0]["time"] == 24.34  # hand +0.24
    assert events["xc:5000m"]["band"] == [] and events["xc:5000m"]["now"] is None


def test_progress_with_no_races(coach):
    a = add_athlete(coach)
    assert coach.get(f"/athletes/{a['id']}/progress").json()["events"] == []


def test_progress_actual_vs_app(coach):
    a = add_athlete(coach)
    aid = a["id"]
    for days, mark in [(60, 54.0), (50, 53.6), (40, 53.0), (30, 53.4)]:
        coach.post(f"/athletes/{aid}/marks", json={"date": d(days), "event": "400m", "mark": mark})
    e = coach.get(f"/athletes/{aid}/progress").json()["events"][0]
    first, *rest = e["points"]
    assert "predicted" not in first  # nothing logged before the first race
    for p in rest:
        assert p["diff"] == round(p["time"] - p["predicted"], 2)
    vs = e["vs_app"]
    assert vs["races"] == len(rest)
    assert vs["faster"] == sum(p["diff"] < 0 for p in rest)
    assert vs["avg_miss"] == round(sum(abs(p["diff"]) for p in rest) / len(rest), 2)
    assert e["seasons"][-1]["vs_app"]["races"] >= 1


def test_each_season_has_the_home_page_trend(coach):
    aid = add_athlete(coach)["id"]
    for day, mark in [("2024-04-01", 55.0), ("2024-04-10", 54.0),                         # two races: the second against the first
                      ("2025-04-01", 54.1), ("2025-04-10", 53.9), ("2025-04-20", 54.2),  # -0.4% on the opener
                      ("2026-04-01", 55.0), ("2026-04-10", 54.6), ("2026-04-20", 54.9)]:  # behind 2025, and faster lately
        coach.post(f"/athletes/{aid}/marks", json={"date": day, "event": "400m", "mark": mark})
    coach.post(f"/athletes/{aid}/marks", json={"date": "2026-04-01", "event": "200m", "mark": 24.0})
    events = {e["event"]: e for e in coach.get(f"/athletes/{aid}/progress").json()["events"]}
    assert [(s["trend"], s["trend_pct"], s["standing_pct"], s["standing_from"]) for s in events["400m"]["seasons"]] == [
        ("improving", -1.8, -1.8, "First Race"), ("flat", -0.4, -0.2, "Pre-Season Best"), ("improving", -0.7, 1.3, "Pre-Season Best")]
    assert [s["early"] for s in events["400m"]["seasons"]] == [True, False, False]
    assert events["200m"]["seasons"][0]["early"] is False
    assert events["200m"]["seasons"][0]["trend"] is None and events["200m"]["seasons"][0]["standing_pct"] is None  # one race: nothing to compare yet
