import pytest

from racepred.models.baseline_400 import InputError
from racepred.models.model_middle import Race, predict_middle, profile_marks


def test_800_from_800_marks():
    r = predict_middle("800m", [Race("800m", 125.0, 40), Race("800m", 126.5, 7)], "M")
    assert 121 < r["prediction"] < 130
    assert r["range_low"] < r["prediction"] < r["range_high"]
    assert r["range_coverage"] == 0.80


def test_1500_and_mile_are_consistent_with_1600():
    races = [Race("1600m", 300.0, 30), Race("1600m", 302.0, 7)]
    p1600 = predict_middle("1600m", races, "M")
    p1500 = predict_middle("1500m", races, "M")
    assert p1500["prediction"] < p1600["prediction"]
    assert set(p1600["equivalents"]) == {"1500m", "1600m", "Mile"}


def test_other_events_only_gives_wider_range_and_warning():
    with_mark = predict_middle("1600m", [Race("1600m", 330.0, 10)], "F")
    without = predict_middle("1600m", [Race("800m", 150.0, 10)], "F")
    assert (without["range_high"] - without["range_low"]) > (with_mark["range_high"] - with_mark["range_low"])
    assert any("other events only" in w for w in without["warnings"])


def test_nothing_usable_returns_none():
    assert predict_middle("800m", [], "M") is None


def test_bad_inputs():
    with pytest.raises(InputError):
        predict_middle("400m", [Race("800m", 120.0)], "M")
    with pytest.raises(InputError):
        predict_middle("800m", [Race("800m", -1.0)], "M")
    with pytest.raises(InputError):
        predict_middle("800m", [Race("100m", 12.0)], "M")


def test_profile_marks_convert_to_families():
    marks = profile_marks([Race("1500m", 250.0), Race("mile", 290.0), Race("800m", 125.0)])
    assert set(marks) == {"1600", "800"}
    assert marks["1600"] < 290.0


def test_cross_country_alone_predicts_and_stays_out_of_profile():
    r = predict_middle("1600m", [Race("xc:5000m", 17 * 60.0, 60)], "M")
    assert 4 * 60 < r["prediction"] < 6 * 60
    assert "xc" not in r["profile_marks"]
