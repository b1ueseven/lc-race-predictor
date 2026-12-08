import pytest

from racepred.models import model_100
from racepred.models.baseline_400 import InputError
from racepred.models.model_100 import predict_100


def test_nothing_entered_returns_none():
    assert predict_100() is None


def test_pr_only_returns_pr_and_measured_range():
    r = predict_100(pr_100=11.0)
    assert r["prediction"] == pytest.approx(11.0)
    lo, hi = model_100.RANGE_WITH_100["M"]
    assert (r["range_low"], r["range_high"]) == pytest.approx((11.0 + lo, 11.0 + hi))
    assert r["range_coverage"] == 0.80


def test_conversions_by_sex():
    m = predict_100(pr_200=23.0)
    f = predict_100(pr_200=26.0, sex="F")
    assert m["prediction"] == pytest.approx(23.0 * 0.357 + 3.28)
    assert f["prediction"] == pytest.approx(26.0 * 0.376 + 2.92)
    assert f["range_high"] - f["prediction"] == pytest.approx(model_100.RANGE_WITHOUT_100["F"][1])


def test_indoor_60_conversion():
    assert predict_100(pr_60=7.0)["prediction"] == pytest.approx(7.0 * 1.542 + 0.34)


def test_blend_worked_example():
    r = predict_100(pr_100=11.0, recent_100=11.2, pr_200=22.5)
    conv = 22.5 * 0.357 + 3.28
    expected = (11.0 * 0.35 + 11.2 * 0.10 + conv * 0.10) / 0.55
    assert r["prediction"] == pytest.approx(expected)


def test_hand_time_adds_024():
    assert predict_100(pr_100=11.0, pr_100_hand=True)["prediction"] == pytest.approx(11.24)


def test_wind_adjustment_tail_and_head():
    assert predict_100(pr_100=11.0, wind=2.0)["prediction"] == pytest.approx(10.90)
    assert predict_100(pr_100=11.0, wind=-2.0)["prediction"] == pytest.approx(11.12)
    assert predict_100(pr_100=11.0, wind=0.0)["prediction"] == pytest.approx(11.0)


def test_fatigue_and_taper():
    assert predict_100(pr_100=11.0, fatigue=5)["prediction"] == pytest.approx(11.12)
    assert predict_100(pr_100=11.0, prediction_type="Championship/Tapered")["prediction"] == pytest.approx(10.93)


@pytest.mark.parametrize("kwargs", [
    dict(pr_100=-1), dict(pr_100=11, sex="X"), dict(pr_100=11, fatigue=6),
    dict(pr_100=11, prediction_type="Next Season Potential"), dict(pr_100=11, wind=7.0),
])
def test_invalid_inputs(kwargs):
    with pytest.raises(InputError):
        predict_100(**kwargs)


def test_unusual_flying_30_warns():
    r = predict_100(fly_30=6.0)
    assert r["warnings"] and "Flying 30" in r["warnings"][0]


def test_wind_aided_pr_is_converted_to_still_air():
    r = predict_100(pr_100=10.70, pr_100_wind=4.8)
    assert r["prediction"] == pytest.approx(10.70 + 4.8 * 0.05)
    assert any("wind-aided" in w for w in r["warnings"])


def test_headwind_mark_is_credited():
    r = predict_100(recent_100=11.13, recent_100_wind=-1.8)
    assert r["prediction"] == pytest.approx(11.13 - 1.8 * 0.06)
    assert not r["warnings"]


def test_legal_wind_mark_has_no_warning():
    assert not predict_100(pr_100=11.0, pr_100_wind=1.9)["warnings"]


def test_mark_wind_out_of_bounds():
    with pytest.raises(InputError):
        predict_100(pr_100=11.0, pr_100_wind=9.0)
