import itertools
import random

import pytest

from racepred.models.baseline_400 import (
    InputError,
    goal_targets,
    predict_400,
    special_endurance_warning,
)
from tests import legacy_predictor

TYPES = ["Current Fitness", "Championship/Tapered", "Next Season Potential"]


def _maybe(rng, lo, hi):
    return None if rng.random() < 0.3 else round(rng.uniform(lo, hi), 2)


def test_matches_original_model_for_valid_inputs():
    """The refactor must not change any number the original produced."""
    rng = random.Random(42)
    for _ in range(5000):
        args = dict(
            pr_100=_maybe(rng, 10.3, 14.5),
            pr_200=_maybe(rng, 20.5, 30.0),
            pr_400=_maybe(rng, 45.0, 70.0),
            recent_400=_maybe(rng, 45.0, 72.0),
            relay_400_split=_maybe(rng, 44.0, 70.0),
            special_distance=rng.choice([150, 200, 300]),
            special_time=_maybe(rng, 15.0, 45.0),
            fatigue=rng.randint(1, 5),
            prediction_type=rng.choice(TYPES),
        )
        old = legacy_predictor.predict_400(**args)
        new = predict_400(**args)
        if old is None:
            assert new is None
            continue
        for key in ("prediction", "limiter"):
            assert new[key] == pytest.approx(old[key], abs=1e-9), key
        assert [(l, pytest.approx(v), w) for l, v, w in new["estimates"]] == old["estimates"]


def test_worked_example():
    r = predict_400(11.0, 22.5, 50.0, 50.4, None, None, None, 3, "Current Fitness")
    # (50*.35 + 50.4*.40 + 50.8*.10 + 51.2*.05) / .90 = 45.3 / .90
    assert r["prediction"] == pytest.approx(50.3333333, abs=1e-6)
    assert r["range_low"] == pytest.approx(r["prediction"] - 1.70)
    assert r["range_high"] == pytest.approx(r["prediction"] + 2.00)
    assert r["range_coverage"] == 0.80
    assert r["limiter"] == "Top-End Speed/Max Velocity"  # 50.0 vs 50.8 from the 200
    assert r["warnings"] == []


def test_no_marks_returns_none():
    assert predict_400(None, None, None, None, None, None, None, 3, "Current Fitness") is None


def test_special_time_without_distance_is_an_error():
    # The old app defaulted the dropdown to 150, so this silently became a 150.
    with pytest.raises(InputError, match="Choose the special endurance distance"):
        predict_400(None, None, 52.0, None, None, None, 36.5, 3, "Current Fitness")


@pytest.mark.parametrize("distance", [100, 250, 350, 600])
def test_unsupported_special_distance_is_a_clear_error(distance):
    # The original crashed with UnboundLocalError here.
    with pytest.raises(InputError, match="isn't supported"):
        predict_400(None, None, 52.0, None, None, distance, 30.0, 3, "Current Fitness")


def test_unsupported_distance_without_time_is_ignored():
    r = predict_400(None, None, 52.0, None, None, 600, None, 3, "Current Fitness")
    assert r["prediction"] == pytest.approx(52.0)


def test_300_time_entered_as_150_warns():
    r = predict_400(None, None, 52.0, None, None, 150, 36.5, 3, "Current Fitness")
    assert any("300m" in w for w in r["warnings"])


def test_plausible_special_time_does_not_warn():
    assert special_endurance_warning(300, 36.5) is None
    assert special_endurance_warning(150, 17.2) is None


@pytest.mark.parametrize("bad", [0, -1.0])
def test_non_positive_marks_rejected(bad):
    with pytest.raises(InputError):
        predict_400(None, None, bad, None, None, None, None, 3, "Current Fitness")


@pytest.mark.parametrize("fatigue", [0, 6])
def test_fatigue_out_of_range_rejected(fatigue):
    with pytest.raises(InputError):
        predict_400(None, None, 52.0, None, None, None, None, fatigue, "Current Fitness")


def test_unknown_prediction_type_rejected():
    with pytest.raises(InputError):
        predict_400(None, None, 52.0, None, None, None, None, 3, "Tomorrow")


@pytest.mark.parametrize(
    "pr_200,pr_400,expected",
    [(22.0, 51.0, "Speed Endurance"), (23.0, 51.0, "Top-End Speed/Max Velocity"), (22.5, 51.0, "Balanced")],
)
def test_limiter(pr_200, pr_400, expected):
    r = predict_400(None, pr_200, pr_400, None, None, None, None, 3, "Current Fitness")
    assert r["limiter"] == expected


def test_goal_targets_match_original_app_logic():
    for gap, expected_200, expected_300, status in [
        (-0.2, 22.9, 35.6, "within"),
        (0.5, 22.9, 35.6, "close"),
        (1.0, 22.8, 35.2, "aggressive"),
        (2.0, 22.65, 34.8, "long_term"),
    ]:
        t = goal_targets(50.0 + gap, 50.0, 23.0, 300, 36.0)
        assert t["suggested_200"] == pytest.approx(expected_200)
        assert t["suggested_300"] == pytest.approx(expected_300)
        assert t["status"] == status


def test_goal_targets_without_supporting_marks():
    t = goal_targets(51.0, 50.0, None, None, None)
    assert t["suggested_200"] == pytest.approx((50.0 - 5.8) / 2)
    assert t["suggested_300"] == pytest.approx(37.5)


def test_speed_only_range_is_wider_and_skewed_slow():
    r = predict_400(11.0, 22.5, None, None, None, None, None, 3, "Current Fitness")
    assert r["range_high"] - r["prediction"] == pytest.approx(6.20)
    assert r["prediction"] - r["range_low"] == pytest.approx(1.70)


def test_girls_use_their_own_speed_conversion():
    boys = predict_400(None, 26.5, None, None, None, None, None, 3, "Current Fitness")
    girls = predict_400(None, 26.5, None, None, None, None, None, 3, "Current Fitness", "F")
    assert boys["prediction"] == pytest.approx(26.5 * 2 + 5.8)
    assert girls["prediction"] == pytest.approx(26.5 * 2.371 - 2.46)
    assert girls["range_high"] - girls["prediction"] == pytest.approx(6.49)


def test_sex_only_changes_speed_conversions():
    # With only 400 marks, boys and girls get the same prediction and range.
    b = predict_400(None, None, 60.0, 61.0, None, None, None, 3, "Current Fitness")
    g = predict_400(None, None, 60.0, 61.0, None, None, None, 3, "Current Fitness", "F")
    assert (b["prediction"], b["range_low"], b["range_high"]) == (g["prediction"], g["range_low"], g["range_high"])


def test_girls_limiter_and_goal_use_girls_conversion():
    # 61.0 vs 2.371*26.5-2.46 = 60.37: balanced for girls; the boys formula says speed endurance.
    assert predict_400(None, 26.5, 61.0, None, None, None, None, 3, "Current Fitness", "F")["limiter"] == "Balanced"
    assert predict_400(None, 26.5, 61.0, None, None, None, None, 3, "Current Fitness")["limiter"] == "Speed Endurance"
    t = goal_targets(62.0, 60.0, None, None, None, "F")
    assert t["suggested_200"] == pytest.approx((60.0 + 2.46) / 2.371)


def test_unknown_sex_rejected():
    with pytest.raises(InputError):
        predict_400(None, None, 52.0, None, None, None, None, 3, "Current Fitness", "Z")
