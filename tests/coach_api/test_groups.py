"""Event groups: filled in from races, coach picks on top, and the group summary."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from coach_api import groups as G

from .test_api import add_athlete, d


def races(*items):
    """("800m", n) or ("5000m", n, "xc"): n races each, a week apart, the last item's most recent."""
    out, day = [], date(2026, 3, 1)
    for event, n, *venue in items:
        for _ in range(n):
            out.append(SimpleNamespace(event=event, date=day, venue=venue[0] if venue else "outdoor", kind="race"))
            day += timedelta(days=1)
    return out


@pytest.mark.parametrize("run, group", [
    ([("100m", 3), ("200m", 2), ("400m", 1)], G.SPRINTS),
    ([("400m", 4), ("800m", 2)], G.SPRINTS),
    ([("800m", 3), ("1600m", 3), ("400m", 4)], G.MID),
    ([("1600m", 5), ("3200m", 3), ("800m", 1)], G.DISTANCE),
    ([("1600m", 4)], G.MID),
    ([("5000m", 6, "xc"), ("1600m", 4)], G.DISTANCE),
    ([("5000m", 8, "xc"), ("800m", 3), ("1600m", 2)], G.MID),  # cross country doesn't outvote the track
    ([("5000m", 6, "xc")], G.DISTANCE),
    ([("110mH", 3), ("300mH", 3), ("200m", 4)], G.HURDLES),
    ([("100m", 3), ("100mH", 3)], G.HURDLES),
    ([], None),
])
def test_automatic(run, group):
    assert G.automatic(races(*run)) == group


def test_automatic_uses_the_last_year_only():
    old = [SimpleNamespace(event="100m", date=date(2024, 4, i + 1), venue="outdoor", kind="race") for i in range(9)]
    assert G.automatic(old + races(("800m", 2))) == G.MID
    assert G.automatic(old) == G.SPRINTS  # last raced long ago: that year still says what they run


@pytest.mark.parametrize("typed, known, other", [
    ("Sprints", ["Sprints"], None), ("sprint", ["Sprints"], None), ("400", ["Sprints"], None),
    ("Middle Distance", ["Mid Distance"], None), ("Distance", ["Distance"], None), ("800/1600", ["Mid Distance"], None),
    ("1600/3200", ["Distance"], None), ("Sprints/Hurdles", ["Sprints", "Hurdles"], None),
    ("300 Hurdles", ["Hurdles"], None), ("1600", [], None), ("Throws", [], "Throws"), ("", [], None), (None, [], None),
])
def test_read_typed(typed, known, other):
    assert G.read_typed(typed) == (known, other)


def log(c, a, event, *marks, start=60):
    for i, m in enumerate(marks):
        r = c.post(f"/athletes/{a['id']}/marks", json={"date": d(start - i * 7), "event": event, "mark": m})
        assert r.status_code == 200, r.text


def test_group_follows_races_until_a_coach_picks(coach):
    a = add_athlete(coach, event_group=None)
    assert a["event_group"] is None
    log(coach, a, "200m", 23.5, 23.4)
    got = coach.get("/athletes").json()[0]
    assert (got["event_group"], got["event_group_picked"], got["event_group_auto"]) == ("Sprints", False, "Sprints")
    url = f"/athletes/{a['id']}"
    got = coach.patch(url, json={"event_group": "Hurdles", "event_group_2": "Sprints"}).json()
    assert (got["event_group"], got["event_group_2"], got["event_group_picked"]) == ("Hurdles", "Sprints", True)
    assert coach.patch(url, json={"grad_year": 2028}).json()["event_group_2"] == "Sprints"  # left alone
    got = coach.patch(url, json={"event_group": None, "event_group_2": None}).json()
    assert (got["event_group"], got["event_group_2"], got["event_group_picked"]) == ("Sprints", None, False)
    assert coach.patch(url, json={"event_group_2": "Throws"}).status_code == 422
    coach.patch(url, json={"event_group_2": "Hurdles"})
    assert coach.delete(url).status_code == 200


def test_home_summarizes_each_group(coach):
    a = add_athlete(coach, first_name="Ann", event_group=None, event_group_2="Mid Distance")
    b = add_athlete(coach, first_name="Bo", event_group=None)
    add_athlete(coach, first_name="Cy", event_group=None)
    log(coach, a, "400m", 54.0, 53.0, start=20)
    log(coach, b, "800m", 125.0, 124.9, 125.2, start=25)
    home = coach.get("/team/home").json()
    by = {g["name"]: g for g in home["groups"]}
    assert set(by) == {"Sprints", "Mid Distance"} and home["ungrouped"] == 1
    assert (by["Sprints"]["athletes"], by["Mid Distance"]["athletes"]) == (1, 2)
    assert by["Sprints"]["recent_prs"] == 1 and by["Sprints"]["gap"] is None
    assert {tuple(r["groups"]) for r in home["recent_prs"] if r["name"].startswith("Ann")} == {("Sprints", "Mid Distance")}


def test_one_race_athletes_are_left_out_of_the_counts_only(coach):
    a = add_athlete(coach, first_name="Ann", event_group=None)
    b = add_athlete(coach, first_name="Bo", event_group="Sprints")
    log(coach, a, "400m", 54.0, 53.0, start=20)
    log(coach, b, "400m", 56.0, start=500)
    log(coach, b, "400m", 55.0, start=20)  # a PR, but the only race in the past year
    home = coach.get("/team/home").json()
    [g] = home["groups"]
    assert (g["athletes"], g["recent_prs"], home["few_races"], home["ungrouped"]) == (1, 1, 1, 0)
    assert {r["athlete_id"]: r["groups"] for r in home["recent_prs"]} == {a["id"]: ["Sprints"], b["id"]: []}
    assert [r["event_group"] for r in coach.get("/athletes").json()] == ["Sprints", "Sprints"]
    log(coach, b, "200m", 25.0, start=10)
    home = coach.get("/team/home").json()
    assert (home["groups"][0]["athletes"], home["few_races"]) == (2, 0)


def test_shared_gap_needs_three_athletes():
    from coach_api.team_home import group_summary
    found = {i: G.Group("Sprints") for i in range(5)}
    snaps = {0: {"limiter": "Speed Endurance"}, 1: {"limiter": "Speed Endurance"}, 2: {"limiter": "Balanced"},
             3: {"limiter": None}}
    [g] = group_summary(found, snaps, [], [], [])
    assert (g["compared"], g["gap"]) == (3, None)
    snaps[4] = {"limiter": "Speed Endurance"}
    [g] = group_summary(found, snaps, [], [], [])
    assert (g["compared"], g["gap"]) == (4, {"labels": ["Speed Endurance"], "athletes": 3})
