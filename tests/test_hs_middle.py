import datetime as dt

import pytest

from racepred.models import hs_middle, likely_range
from server.coach_api.predictions import MarkIn, predict_all


def _p(res, event):
    return next(p for p in res["predictions"] if p["event"] == event)


def test_weights_ship_with_the_package():
    w = hs_middle.load_weights()
    assert set(w["800m"]) == {"in_season", "opener"} and len(w["1600m"]["in_season"]) == 10


def test_season_of():
    assert hs_middle.season_of(dt.date(2026, 4, 1)) == 2026
    assert hs_middle.season_of(dt.date(2026, 10, 1)) == 2027


def test_xc_inputs_most_recent_fall_and_growth():
    xc = [(dt.date(2025, 10, 1), "5000m", 1080.0), (dt.date(2026, 10, 1), "5000m", 1000.0)]
    best, growth = hs_middle.xc_inputs(xc, "1600m", dt.date(2027, 3, 20))
    assert abs(best - 1000.0 * (1600 / 5000) ** 1.07) < 1e-9
    assert growth < 0  # faster than the fall before
    assert hs_middle.xc_inputs(xc, "1600m", dt.date(2028, 3, 20)) == (None, None)  # too old


def test_app_applies_correction_and_can_turn_it_off():
    marks = [MarkIn(dt.date(2026, 4, 10), "1600m", 290.0), MarkIn(dt.date(2026, 5, 1), "1600m", 285.0),
             MarkIn(dt.date(2026, 10, 20), "5000m", 1000.0, venue="xc")]
    day = dt.date(2027, 3, 25)
    off = _p(predict_all(marks, [], "M", day, hs_adjust=False), "1600m")
    on = _p(predict_all(marks, [], "M", day), "1600m")
    assert on["prediction"] != off["prediction"]
    assert any("season opener" in u and "cross country" in u for u in on["inputs_used"])
    assert on["range_low"] < on["prediction"] < on["range_high"]
    # Once there is a race this spring, the range is set by speed and races run (likely_range), around the corrected time.
    marks.append(MarkIn(dt.date(2027, 3, 25), "1600m", 284.0))
    off = _p(predict_all(marks, [], "M", day, hs_adjust=False), "1600m")
    on = _p(predict_all(marks, [], "M", day), "1600m")
    low, high = likely_range.adjust("1600m", "M", on["prediction"], "in_season", 3)
    assert (on["range_low"], on["range_high"]) == pytest.approx((low, high), abs=0.02)
