import datetime as dt
from dataclasses import replace

import numpy as np
import pytest

from racepred.models import likely_range as model
from racepred.validation import by_group, likely_range as V
from server.coach_api.predictions import PREDICTED_EVENTS, Inputs, MarkIn, predict_all, range_case

DAY = dt.date(2027, 4, 20)


def _races(event, *times, year=2027):
    return [MarkIn(dt.date(year, 3, 20) + dt.timedelta(days=7 * i), event, t) for i, t in enumerate(times)]


def _p(marks, event, sex="M", **kw):
    return next(p for p in predict_all(marks, [], sex, DAY, **kw)["predictions"] if p["event"] == event)


def _share(p):
    return (p["range_high"] - p["range_low"]) / p["prediction"]


def test_weights_are_sensible():
    w = model.load_weights()
    for event in PREDICTED_EVENTS:
        for case, by_sex in w[event].items():
            for fit in by_sex.values():
                assert -0.15 < fit["low"][0] < 0 < fit["high"][0] < 0.15
        assert set(w[event]["in_season"]) == {"M", "F"}


@pytest.mark.parametrize("event,fast,slow", [("100m", 11.2, 15.0), ("400m", 50.0, 70.0), ("800m", 118.0, 165.0)])
def test_slower_athletes_get_a_wider_range(event, fast, slow):
    assert _share(_p(_races(event, slow, slow), event)) > 1.2 * _share(_p(_races(event, fast, fast), event))


def test_one_race_is_wider_than_two():
    assert _share(_p(_races("200m", 25.5), "200m")) > _share(_p(_races("200m", 25.5, 25.5), "200m"))


def test_only_the_range_moves(monkeypatch):
    marks = _races("400m", 60.0, 59.0)
    after = _p(marks, "400m")
    monkeypatch.setattr(model, "load_weights", dict)
    before = _p(marks, "400m")
    assert after["prediction"] == before["prediction"] and after["range_low"] != before["range_low"]


def test_cases():
    def case(marks, event="1600m"):
        return range_case(event, Inputs(marks, [], DAY))
    assert case(_races("800m", 125.0)) == ("new", 0)
    assert case(_races("mile", 290.0)) == ("in_season", 1)
    assert case([MarkIn(dt.date(2026, 5, 20), "1600m", 290.0)]) == ("opener", 1)


def test_fit_recovers_a_known_spread_and_holds_80_percent():
    rng = np.random.default_rng(0)
    pred = rng.uniform(50, 70, 6000)
    actual = pred * np.exp(rng.normal(0, 0.02 * (pred / 60) ** 2))
    races = [by_group.Race("a", "T", "M", 9, "400m", 2026, a, p, p, p, None, 3, True, "", "in_season", 3)
             for a, p in zip(actual, pred)]
    done = V.apply(races, V.fit(races))
    for keep in (lambda r: r.predicted < 55, lambda r: r.predicted > 65):
        got = [r.low <= r.actual <= r.high for r in done if keep(r)]
        assert np.mean(got) == pytest.approx(0.80, abs=0.03)
    assert V.apply([replace(races[0], case="opener")], V.fit(races))[0].low == races[0].low
