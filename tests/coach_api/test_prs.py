"""One PR rule everywhere: athlete page, race history, meet results and team home."""

from .test_meets import iso, meet, runner


def save(c, aid, day, mark, event="400m", **kw):
    r = c.post(f"/athletes/{aid}/marks", json={"date": iso(day), "event": event, "mark": mark, **kw})
    assert r.status_code == 200, r.text
    return r.json()["mark"]


def races(c, aid):
    return {m["id"]: m for g in c.get(f"/athletes/{aid}/races").json()["seasons"] for m in g["marks"]}


def test_history_marks_standing_and_past_prs(coach):
    aid = runner(coach, "Ava")["id"]
    first, past, slower, now = (save(coach, aid, d, t) for d, t in ((-90, 60.0), (-60, 59.0), (-40, 59.5), (-5, 58.2)))
    assert first["pr"] is None and slower["pr"] is None  # a first race isn't a PR
    assert now["pr"] == {"event": "400m", "previous": 59.0, "improvement": 0.8, "current": True}
    got = races(coach, aid)
    assert got[first["id"]]["pr"] is None and got[slower["id"]]["pr"] is None
    assert got[past["id"]]["pr"]["current"] is False
    assert got[now["id"]]["pr"]["current"] is True


def test_logging_an_old_race_is_not_a_new_pr(coach):
    aid = runner(coach, "Ava")["id"]
    save(coach, aid, -90, 60.0)
    save(coach, aid, -5, 58.0)
    assert save(coach, aid, -50, 59.0)["pr"]["current"] is False


def test_new_prs_on_profile_are_recent_and_standing(coach):
    aid = runner(coach, "Ava")["id"]
    save(coach, aid, -90, 60.0)
    save(coach, aid, -50, 59.0)
    assert coach.get(f"/athletes/{aid}").json()["new_prs"] == []  # over 30 days ago
    save(coach, aid, -9, 58.5)
    save(coach, aid, -2, 58.0)
    save(coach, aid, -2, 25.0, "200m")  # a first 200
    save(coach, aid, -1, 57.0, kind="relay_split")
    rows = coach.get(f"/athletes/{aid}").json()["new_prs"]
    assert [(r["event"], r["mark"], r["improvement"]) for r in rows] == [("400m", 58.0, 0.5)]


def test_hand_time_and_two_races_a_day_agree_everywhere(coach):
    hand = runner(coach, "Hand")["id"]
    save(coach, hand, -40, 11.35, "100m")
    save(coach, hand, -2, 11.2, "100m", hand_timed=True)  # 11.44 FAT, so not a PR
    rounds = runner(coach, "Rounds")["id"]
    save(coach, rounds, -40, 52.0)
    save(coach, rounds, -2, 51.5)
    save(coach, rounds, -2, 51.0)
    m = meet(coach, days=-2)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "100m", "athlete_ids": [hand]})
    coach.post(f"/meets/{m['id']}/entries", json={"event": "400m", "athlete_ids": [rounds]})
    gains = {r["athlete_id"]: (r["pr"], r["pr_gain"]) for r in coach.get(f"/meets/{m['id']}").json()["entries"]}
    assert gains == {hand: (False, None), rounds: (True, 1.0)}
    assert coach.get(f"/athletes/{hand}").json()["new_prs"] == []
    assert [r["improvement"] for r in coach.get(f"/athletes/{rounds}").json()["new_prs"]] == [1.0]
    home = coach.get("/team/home").json()["recent_prs"]
    assert [(r["athlete_id"], r["mark"], r["improvement"]) for r in home] == [(rounds, 51.0, 1.0)]


def test_wind_aided_race_still_counts_and_carries_its_wind(coach):
    aid = runner(coach, "Ava")["id"]
    save(coach, aid, -40, 12.5, "100m", wind=1.0)
    save(coach, aid, -2, 12.2, "100m", wind=2.4)
    m = meet(coach, days=-2)
    coach.post(f"/meets/{m['id']}/entries", json={"event": "100m", "athlete_ids": [aid]})
    row = coach.get(f"/meets/{m['id']}").json()["entries"][0]
    assert row["pr"] is True and row["result_wind"] == 2.4
    assert coach.get(f"/athletes/{aid}").json()["new_prs"][0]["wind"] == 2.4
    assert coach.get("/team/home").json()["recent_prs"][0]["wind"] == 2.4
    assert [p["wind"] for p in coach.get(f"/athletes/{aid}/progress").json()["events"][0]["points"]] == [1.0, 2.4]
