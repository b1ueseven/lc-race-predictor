"""The retest must report nothing when there is nothing, and find an effect that is there."""

import datetime as dt

import numpy as np

from racepred.validation import profile_hs_check as hc


def _schedule(n=250, seed=0):
    """Made-up athletes racing 100/200/400 four to seven times in each of two seasons."""
    rng = np.random.default_rng(seed)
    rows, grade = [], {}
    for i in range(n):
        speed = rng.normal(1, 0.05)
        for year in (2025, 2026):
            grade[(f"a{i}", year)] = 10 + year - 2025
            for event, base in (("100", 11.8), ("200", 24.2), ("400", 55.0)):
                ability = base * speed * (1 + rng.normal(0, 0.03))
                for k in range(rng.integers(4, 8)):
                    rows.append((f"a{i}", "M", event, dt.date(year, 4, 1) + dt.timedelta(days=7 * k), ability))
    return rows, grade


def test_calibration_null_and_known_effect():
    cal = hc.calibration(*_schedule(), runs=6)
    assert abs(cal[0.0][0]) < 0.25
    assert cal[0.5][0] > 0.5


def test_held_out_race_never_reaches_the_profile():
    rows, grade = _schedule(n=40)
    before = hc.build(rows, grade)
    first = {}
    for r in rows:
        first.setdefault((r[0], r[3].year, r[2]), r[3])
    # make every season's first race absurdly fast: the "first race held out" profiles must not move
    changed = [(a, s, e, d, m * 0.8 if first[(a, d.year, e)] == d and d.year == 2025 else m)
               for a, s, e, d, m in rows]
    after = hc.build(changed, grade)
    gaps = [{(r["group"], r["event"]): r["gap"] for r in rs if r["point"] == 0.0} for rs in (before, after)]
    shared = gaps[0].keys() & gaps[1].keys()
    assert len(shared) > 80
    assert all(gaps[0][k] == gaps[1][k] for k in shared)


def test_mean_ci_and_hits():
    m, lo, hi = hc.mean_ci([("a", 1.0), ("a", 1.0), ("b", 3.0), ("c", 1.0)])
    assert m == 1.5 and lo >= 1.0 and hi <= 3.0
    group = [{"group": 1, "athlete": "a", "flag": True, "gap": 1.2, "gain": 3.0, "slow": 0.0},
             {"group": 1, "athlete": "a", "flag": False, "gap": 0.0, "gain": 1.0, "slow": 1.0}]
    assert hc.chosen_minus_rest(group, "gain", hc.flagged) == [("a", 2.0)]
    assert hc.chosen_minus_rest(group, "gain", hc.weakest) == [("a", -2.0)]
    assert hc.hits(group, "gain", hc.flagged) == ([("a", 1.0)], [("a", 0.5)])
