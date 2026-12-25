"""Merging the app's teams into the season pages without counting a race twice."""
import csv
import datetime as dt
import random

import pytest

from racepred.ingest import app_export
from racepred.validation import update_models
from server.coach_api.predictions import MarkIn
from server.coach_api.training import MARK_COLS


def race(day, event, mark, venue="outdoor"):
    m = MarkIn(day, event, mark, venue=venue)
    m.converted = False
    return m


def make_school(rng, tag, n=12):
    """athlete -> (sex, races): two springs of 800s and 1600s, and the fall between."""
    out = {}
    for i in range(n):
        sex, base = "MF"[i % 2], rng.uniform(125, 150)
        races = []
        for year, gain in ((2025, 1.0), (2026, 0.975)):
            for k in range(4):
                day = dt.date(year, 3, 20) + dt.timedelta(days=14 * k)
                races.append(race(day, "800m", round(base * gain * rng.uniform(.985, 1.02), 2)))
                races.append(race(day, "1600m", round(base * 2.2 * gain * rng.uniform(.985, 1.02), 2)))
        races.append(race(dt.date(2025, 10, 1), "5000m", round(base * 7.9, 1), "xc"))
        out[f"{tag}{i}"] = (sex, sorted(races, key=lambda m: m.date))
    return out


def pages_of(schools):
    hist = {a: marks for s in schools.values() for a, (_, marks) in s.items()}
    info = {a: (t, sex) for t, s in schools.items() for a, (sex, _) in s.items()}
    return hist, info


def write_export(folder, teams, extra=()):
    folder.mkdir(exist_ok=True)
    with open(folder / "marks.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MARK_COLS)
        w.writeheader()
        for team, school in teams.items():
            for a, (sex, marks) in school.items():
                for m in marks:
                    w.writerow(dict(team_key=team, athlete_key=a, sex=sex, grad_year=2027, date=m.date.isoformat(),
                                    event=m.event, mark=m.mark, kind="race", venue=m.venue, hand_timed=0, wind="",
                                    source="manual"))
        w.writerows(extra)
    return folder


@pytest.fixture()
def schools():
    rng = random.Random(3)
    return {t: make_school(rng, t.lower()) for t in ("P", "Q", "R")}


def test_new_school_is_added_whole(schools, tmp_path):
    hist, info = pages_of({"P": schools["P"]})
    n = sum(map(len, hist.values()))
    h, i, (team,) = app_export.merge(hist, info, write_export(tmp_path / "e", {"new": schools["Q"]}))
    assert sum(map(len, h.values())) == 2 * n and team.matched == 0 and not team.same_school
    assert {t for t, _ in i.values()} == {"P", "app:new"}
    assert sum(map(len, hist.values())) == n  # the inputs are left alone


def test_school_in_both_counts_each_race_once(schools, tmp_path):
    hist, info = pages_of(schools)
    # The app's copy: other keys, real dates a few days off, one newcomer, one athlete with a single shared race,
    # and another with one race more than the page.
    app = {f"k{a}": (sex, [race(m.date + dt.timedelta(days=2), m.event, m.mark, m.venue) for m in marks])
           for a, (sex, marks) in schools["P"].items()}
    app["kp1"] = (app["kp1"][0], app["kp1"][1][:1])
    app["kp2"][1].append(race(dt.date(2026, 5, 25), "800m", 131.17))
    app["new"] = ("F", [race(dt.date(2026, 4, 1), "800m", 155.55)])
    h, i, (team,) = app_export.merge(hist, info, write_export(tmp_path / "e", {"x": app}))
    assert team.same_school and team.matched == 12
    assert {t for t, _ in i.values()} == {"P", "Q", "R"}  # one school, so leaving it out leaves all of it out
    assert team.added == 2  # the extra race and the newcomer's
    assert len(h["p1"]) == len(hist["p1"]) and len(h["p2"]) == len(hist["p2"]) + 1
    assert h["p0"][0].date == hist["p0"][0].date + dt.timedelta(days=2)  # real dates win


def test_same_school_twice_on_the_app(schools, tmp_path):
    hist, info = pages_of({"P": schools["P"]})
    again = {f"z{a}": v for a, v in schools["Q"].items()}
    h, i, teams = app_export.merge(hist, info, write_export(tmp_path / "e", {"a": schools["Q"], "b": again}))
    assert [t.added for t in teams] == [12 * 17, 0] and len({t for t, _ in i.values()}) == 2


def test_relays_indoor_and_bad_times_are_left_out(schools, tmp_path):
    base = dict(team_key="t", athlete_key="a", sex="M", grad_year="", date="2026-04-01", event="800m", mark=130,
                kind="race", venue="outdoor", hand_timed=0, wind="", source="manual")
    extra = [base, {**base, "kind": "relay_split"}, {**base, "venue": "indoor"}, {**base, "mark": 13},
             {**base, "event": "300mH", "mark": 42}]
    got = app_export.read(write_export(tmp_path / "e", {}, extra))
    assert [m.mark for _, marks in got["t"].values() for m in marks] == [130]


def test_update_compares_and_writes_only_what_holds_up(schools, tmp_path, monkeypatch):
    hist, info = pages_of(schools)
    good = write_export(tmp_path / "e", {"new": make_school(random.Random(9), "n")})
    monkeypatch.setattr(update_models, "connect", lambda _: None)
    monkeypatch.setattr(update_models.hs_seasons, "load", lambda _: (hist, info))
    out = tmp_path / "w"
    out.mkdir()
    args = ["--db", "x", "--export", str(good), "--write", "--weights-dir", str(out)]
    monkeypatch.setattr(update_models, "TOLERANCE", 10)
    update_models.main(args)
    assert (out / "hs_middle_weights.json").exists()
    for f in out.iterdir():
        f.unlink()
    monkeypatch.setattr(update_models, "TOLERANCE", -10)  # nothing is good enough
    update_models.main(args)
    assert not list(out.iterdir())
