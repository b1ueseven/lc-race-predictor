import math
import random

import pytest

from racepred.models.fitted_middle import (
    FittedMiddle, Marks, available, form, from_family, load_default, to_family,
)


def test_family_conversion_round_trips():
    fam, eq = to_family("1500m", 240.0)
    assert fam == "1600"
    assert eq == pytest.approx(240.0 * (1600 / 1500) ** 1.07)
    assert from_family("1600", eq, "1500m") == pytest.approx(240.0)
    assert to_family("1600m", 300.0) == ("1600", pytest.approx(300.0))
    fam, eq = to_family("mile", 300.0)
    assert eq < 300.0  # a mile is slightly longer than 1600m


def test_form_weights_recent_races_more():
    prior = [(0, 120.0, "outdoor"), (120, 130.0, "outdoor")]
    assert form(prior, math.inf) == pytest.approx(math.sqrt(120 * 130))
    assert form(prior, 30) < form(prior, 120)


def _synthetic(n=800, seed=2):
    """800 = 0.47 x 1600 (men) or 0.48 x 1600 (women), lognormal noise."""
    rng = random.Random(seed)
    data = []
    for i in range(n):
        sex = "M" if i % 2 else "F"
        mile = rng.uniform(260, 320) if sex == "M" else rng.uniform(310, 380)
        k = 0.47 if sex == "M" else 0.48
        true = k * mile
        prior = [(d, true * math.exp(rng.gauss(0, 0.015)), "outdoor") for d in (10, 40)] if i % 3 else []
        data.append((Marks(sex, prior, {"1600": mile}), true * math.exp(rng.gauss(0, 0.015))))
    return data


def test_learns_sex_specific_conversion_and_range():
    model = FittedMiddle("800", 60).fit(_synthetic())
    r = model.predict(Marks("F", [], {"1600": 350.0}))
    assert r["prediction"] == pytest.approx(0.48 * 350, rel=0.01)
    assert r["range_low"] < r["prediction"] < r["range_high"]
    assert available(Marks("M", [(5, 120.0, "outdoor")], {"400": 55.0}), "800") == {"has_800", "400"}


def test_saved_params_give_sensible_predictions():
    m800 = load_default("800")
    r = m800.predict(Marks("M", [(14, 120.0, "outdoor")], {}, False, "800m", "800m"))
    assert 117 < r["prediction"] < 123
    m1600 = load_default("1600")
    r = m1600.predict(Marks("F", [(14, 330.0, "outdoor")], {}, False, "1600m", "1600m"))
    assert 322 < r["prediction"] < 338
    assert r["range_high"] - r["range_low"] > 5
