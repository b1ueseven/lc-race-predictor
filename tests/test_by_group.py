"""Accuracy by kind of athlete (racepred.validation.by_group) and its table on the Track Record page."""

import datetime as dt
import re
from pathlib import Path

import pytest

from racepred.validation import by_group as B
from racepred.validation.hs_seasons import EVENTS, MarkIn

ROOT = Path(__file__).resolve().parents[1]


def _race(athlete="a", predicted=60.0, actual=60.0, **k):
    base = dict(athlete=athlete, team="T", sex="M", grade=9, event="400m", season=2026, actual=actual,
                predicted=predicted, low=predicted - 1, high=predicted + 1, best=None, n_year=1, this_season=False)
    return B.Race(**{**base, **k})


def test_history_and_moment():
    assert [_race(n_year=n).history for n in (0, 1, 2, 3, 5, 6)] == [
        B.HISTORY[0], B.HISTORY[1], B.HISTORY[2], B.HISTORY[3], B.HISTORY[3], B.HISTORY[4]]
    assert [_race(n_year=0).moment, _race().moment, _race(this_season=True).moment] == [B.SEASON[2], B.SEASON[1], B.SEASON[0]]


def test_speed_goes_by_the_prediction_not_the_result():
    races = [_race(str(i), predicted=50.0 + i, actual=90.0 - i) for i in range(30)]
    B.set_speed(races)
    order = [B.SPEEDS.index(r.speed) for r in races]
    assert order == sorted(order) and set(order) == {0, 1, 2, 3}


def test_summary():
    s = B.summary([_race("a", 60, 61.5, best=59.0), _race("b", 60, 60.5)])
    assert s["hit"] == 50 and s["athletes"] == 2 and s["again"] == 1
    assert s["miss"] == pytest.approx((1.5 / 61.5 + 0.5 / 60.5) * 50)
    assert s["gain"] == pytest.approx(1 / 61.5 * 100)


def test_predict_team_uses_earlier_races_only():
    marks = [MarkIn(dt.date(2026, 4, d), "400m", t) for d, t in ((1, 60.0), (10, 59.0), (20, 40.5))]
    for m in marks:
        m.converted = False  # set by hs_seasons.load
    races, unpredicted = B.predict_team(({"a": marks}, {"a": ("T", "M")}, {("a", 2026): 10}, None))
    assert unpredicted == 1 and [r.best for r in races] == [60.0, 59.0]
    assert all(r.predicted > 55 for r in races) and {r.grade for r in races} == {10}
    assert "400m" in EVENTS


def test_track_record_page_matches_the_report():
    page = (ROOT / "web/lib/front-numbers.ts").read_text().split("BY_ATHLETE")[1]
    report = (ROOT / "reports/accuracy_by_group_v1.md").read_text()
    rows = re.findall(r'source: "([^"]+)", races: (\d+), missPct: ([\d.]+), inRangePct: (\d+)', page)
    assert len(rows) == 15
    for name, races, miss, hit in rows:
        cells = next([c.strip() for c in x.split("|")[2:-1]] for x in report.splitlines() if x.startswith(f"| {name} |"))
        assert int(cells[0].replace(",", "")) == int(races)
        assert float(cells[2].rstrip("%")) == pytest.approx(float(miss), abs=0.051)
        assert int(cells[4].rstrip("%")) == int(hit)
