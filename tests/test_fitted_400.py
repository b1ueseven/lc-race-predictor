import math
import random

import pytest

from racepred.models.fitted_400 import Fitted400, Marks, available, form_400


def _synthetic(n=600, seed=1):
    """Athletes whose 400 = 2.2 x 200 + 1.0 (men) or 2.1 x 200 + 6.0 (women), plus noise."""
    rng = random.Random(seed)
    data = []
    for i in range(n):
        sex = "M" if i % 2 else "F"
        pr_200 = rng.uniform(22, 26) if sex == "M" else rng.uniform(25, 30)
        true = 2.2 * pr_200 + 1.0 if sex == "M" else 2.1 * pr_200 + 6.0
        if i % 3:
            prior = [(d, true + rng.gauss(0, 0.8), "outdoor") for d in (7, 21, 60)]
        else:
            prior = []
        data.append((Marks(sex, prior, pr_200=pr_200), true + rng.gauss(0, 0.8)))
    return data


def test_form_400_weights_recent_races_more():
    prior = [(0, 50.0, "outdoor"), (60, 54.0, "outdoor")]
    assert form_400(prior, math.inf) == pytest.approx(52.0)
    assert form_400(prior, 60) == pytest.approx((50.0 + 0.5 * 54.0) / 1.5)
    assert form_400(prior, 14) < form_400(prior, 60)


def test_learns_sex_specific_speed_conversion():
    model = Fitted400(60).fit(_synthetic())
    men = model.coefs["M|pr_200"]
    women = model.coefs["F|pr_200"]
    # coefs: intercept, indoor, slope
    assert men[2] == pytest.approx(2.2, abs=0.15)
    assert women[2] == pytest.approx(2.1, abs=0.15)
    r = model.predict(Marks("F", [], pr_200=27.0))
    assert r["prediction"] == pytest.approx(2.1 * 27 + 6.0, abs=0.4)


def test_range_covers_about_80_percent_of_new_races():
    model = Fitted400(60).fit(_synthetic(seed=1))
    test = _synthetic(seed=2)
    hits = 0
    for m, actual in test:
        r = model.predict(m)
        hits += r["range_low"] <= actual <= r["range_high"]
    assert 0.72 <= hits / len(test) <= 0.88


def test_rare_combination_falls_back_to_a_simpler_fit():
    model = Fitted400(60).fit(_synthetic())
    # Nobody in the training data had a 100 PR, so it is ignored.
    r = model.predict(Marks("M", [], pr_200=23.0, pr_100=11.2))
    assert r["model"] == "M|pr_200"


def test_no_marks_returns_none():
    model = Fitted400(60).fit(_synthetic())
    assert model.predict(Marks("M", [])) is None
    assert available(Marks("M", [])) == frozenset()


def test_save_and_load_round_trip(tmp_path):
    model = Fitted400(60).fit(_synthetic())
    path = tmp_path / "params.json"
    model.save(path)
    loaded = Fitted400.load(path)
    m = Marks("M", [(10, 52.0, "outdoor")], pr_200=23.5)
    assert loaded.predict(m)["prediction"] == pytest.approx(model.predict(m)["prediction"])
    assert loaded.predict(m)["range_low"] == pytest.approx(model.predict(m)["range_low"])
