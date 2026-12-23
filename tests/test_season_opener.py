import datetime as dt

import pytest

from racepred.models import season_opener
from racepred.validation import season_openers as V
from server.coach_api.predictions import PREDICTED_EVENTS, SEASON_OPENER_NOTE, MarkIn, predict_all

SPRING = dt.date(2027, 3, 25)
TIMES = {"100m": 11.6, "200m": 23.6, "400m": 53.0, "800m": 125.0, "1600m": 285.0}


def _p(marks, event, day=SPRING, **kw):
    return next(p for p in predict_all(marks, [], kw.pop("sex", "M"), day, **kw)["predictions"] if p["event"] == event)


def _width(p):
    return p["range_high"] - p["range_low"]


def _last_year(event):
    t = TIMES[event]
    return [MarkIn(dt.date(2026, 4, 10), event, t * 1.01), MarkIn(dt.date(2026, 5, 15), event, t)]


def test_weights_cover_every_event_and_sex():
    w = season_opener.load_weights()
    for event in PREDICTED_EVENTS:
        assert bool(w[event]["shift"]) == (event in season_opener.SHIFT_EVENTS)
        for sex in ("M", "F"):
            lo, hi = w[event]["range"][sex]
            assert -0.10 < lo < 0 < hi < 0.10


@pytest.mark.parametrize("event", PREDICTED_EVENTS)
def test_range_is_wider_until_the_event_is_raced_this_season(event):
    marks = _last_year(event)
    first = _p(marks, event)
    assert SEASON_OPENER_NOTE in first["inputs_used"]
    raced = _p([*marks, MarkIn(SPRING, event, TIMES[event])], event)
    assert SEASON_OPENER_NOTE not in raced["inputs_used"]
    assert _width(first) > _width(raced)


def test_an_indoor_race_or_a_mile_counts_as_this_season():
    marks = [*_last_year("400m"), MarkIn(dt.date(2027, 1, 20), "400m", 53.5, venue="indoor")]
    assert SEASON_OPENER_NOTE not in _p(marks, "400m")["inputs_used"]
    marks = [*_last_year("1600m"), MarkIn(dt.date(2027, 1, 20), "mile", 290.0, venue="indoor")]
    assert SEASON_OPENER_NOTE not in _p(marks, "1600m")["inputs_used"]


def test_last_season_ends_in_july():
    marks = _last_year("200m")
    assert SEASON_OPENER_NOTE not in _p(marks, "200m", dt.date(2026, 7, 15))["inputs_used"]
    assert SEASON_OPENER_NOTE in _p(marks, "200m", dt.date(2026, 8, 15))["inputs_used"]


def test_event_never_raced_keeps_its_own_range():
    p = _p(_last_year("200m"), "400m")
    assert SEASON_OPENER_NOTE not in p["inputs_used"]


def test_tapered_stays_faster_and_next_season_is_untouched():
    marks = _last_year("400m")
    now, tapered = _p(marks, "400m"), _p(marks, "400m", prediction_type="Championship/Tapered")
    assert tapered["prediction"] < now["prediction"]
    assert SEASON_OPENER_NOTE in tapered["inputs_used"]
    nxt = dict(prediction_type="Next Season Potential")
    assert _p(marks, "400m", **nxt) == _p(marks, "400m", hs_adjust=False, **nxt)


def test_shift_is_slower_after_many_races_and_only_for_the_100_and_200():
    one, many = (season_opener.adjust("100m", "M", 11.5, n)["prediction"] for n in (1, 10))
    assert one < 11.5 < many
    assert season_opener.adjust("100m", "M", 11.5, 50) == season_opener.adjust("100m", "M", 11.5, 12)
    assert season_opener.adjust("800m", "M", 125.0, 10)["prediction"] == 125.0
    assert season_opener.adjust("300m", "M", 38.0, 3) is None


def test_slower_athletes_get_a_wider_share():
    def share(t):
        got = season_opener.adjust("400m", "F", t, 3)
        return (got["range_high"] - got["range_low"]) / t
    assert share(58.0) < share(68.0) < share(80.0)
    assert share(120.0) == pytest.approx(share(130.0))  # stops growing


def test_fit_recovers_a_range_that_holds_80_percent():
    rows = [V.Opener(f"t{i % 4}", "MF"[i % 2], "400m", 2025, 60 * (1 + (i % 101 - 50) / 1000), 60.0, 59.0, 61.0,
                     1 + i % 5) for i in range(808)]
    s = V.summary(V.leave_one_team_out(rows))
    assert 78 <= s["hit"] <= 82 and s["miss"] == pytest.approx(V.summary(V.score(rows))["miss"])
