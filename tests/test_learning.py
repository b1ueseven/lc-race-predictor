"""The season-page sums give back the shipped weights, so learning starts from what is in use."""
import numpy as np

from racepred import learning as L
from racepred.models import hs_middle, hs_next_season, season_opener


def test_sums_match_the_shipped_weights():
    sums = L.page_sums()
    assert len(sums["pieces"]) == 19
    shipped = {"hs_middle": hs_middle.load_weights(), "hs_next_season": hs_next_season.load_weights()}
    for name, stored in sums["pieces"].items():
        piece = tuple(name.split("/"))
        schools = [L.Sums.unpack(s) for s in stored["schools"]]
        w, want = L.solve(sum(schools[1:], schools[0]), L.ridge_of(piece)), shipped[piece[0]]
        for k in piece[1:]:
            want = want[k]
        assert np.allclose(w, want["w"] if isinstance(want, dict) else want, atol=2e-5), name
    for name, stored in sums["openers"].items():
        event, sex = name.split("/")
        got = L._range(np.array(stored["points"]), stored["n"], np.array([]))
        assert np.allclose(got, season_opener.load_weights()[event]["range"][sex], atol=.002)


def test_a_season_page_school_is_recognized():
    known = L.unpack_codes(L.page_sums()["codes"][0])
    assert known == L.unpack_codes(L.pack_codes(known))
    assert not known & L.result_codes([("M", "800m", 2026, 999.99)])


def test_workout_size_is_learned_from_results():
    rng = np.random.default_rng(1)
    d = -np.abs(rng.normal(0, .02, 4000))
    for true in (0.3, 1.6):
        rows = [(f"a{i % 200}", x, true * x + e) for i, (x, e) in enumerate(zip(d, rng.normal(.002, .01, 4000)))]
        size, check = L.fit_workouts(rows)
        assert abs(size - true) < .15 and check["used"]
    assert L.fit_workouts(rows[:100])[1]["used"] is False
