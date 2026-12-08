import pytest

from racepred.models.baseline_400 import InputError
from racepred.models.model_200 import predict_200


def test_blend_of_200_marks():
    r = predict_200(pr_200=23.0, recent_200=23.5)
    assert r["prediction"] == pytest.approx((23.0 * 0.35 + 23.5 * 0.10) / 0.45)
    assert r["range_low"] == pytest.approx(r["prediction"] - 0.66)
    assert r["range_high"] == pytest.approx(r["prediction"] + 0.60)


def test_sex_specific_conversions():
    boys = predict_200(pr_100=11.0)
    girls = predict_200(pr_100=13.0, sex="F")
    assert boys["prediction"] == pytest.approx(2.023 * 11.0 + 0.14)
    assert girls["prediction"] == pytest.approx(2.296 * 13.0 - 2.69)
    assert girls["range_high"] - girls["prediction"] == pytest.approx(0.96)  # no 200 mark


def test_workouts_are_optional_and_labelled_as_guesses():
    base = predict_200(pr_200=23.0)
    with_fly = predict_200(pr_200=23.0, fly_30=2.9)
    assert base["prediction"] == pytest.approx(23.0)
    assert with_fly["prediction"] != base["prediction"]
    assert any("guess" in label for label, _, _ in with_fly["estimates"])


def test_implausible_workout_warns():
    r = predict_200(pr_200=23.0, rep_150=40.0)
    assert r["warnings"]


def test_nothing_entered():
    assert predict_200() is None


@pytest.mark.parametrize("kwargs", [dict(pr_200=0), dict(pr_200=23.0, sex="Z"),
                                    dict(pr_200=23.0, fatigue=6),
                                    dict(pr_200=23.0, prediction_type="Next Season Potential")])
def test_invalid_input(kwargs):
    with pytest.raises(InputError):
        predict_200(**kwargs)


def test_taper_and_fatigue():
    assert predict_200(pr_200=23.0, prediction_type="Championship/Tapered")["prediction"] == pytest.approx(22.85)
    assert predict_200(pr_200=23.0, fatigue=5)["prediction"] == pytest.approx(23.24)


def test_workout_conversions_match_how_the_coach_times_them():
    r = predict_200(fly_30=3.0, rep_150=17.0)
    labels = {label: value for label, value, _ in r["estimates"]}
    assert labels["Flying 30 Conversion (guess)"] == pytest.approx(7.0 * 3.0 + 2.2)
    assert labels["150 Rep Conversion (guess)"] == pytest.approx(17.0 * 1.34)
