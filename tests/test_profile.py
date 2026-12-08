import pytest

from racepred.insight.profile import FLAG_AT, event_profile, expected_time
from racepred.models.baseline_400 import InputError


def test_needs_two_events():
    prof = event_profile({"400": 52.0})
    assert prof["events"] == [] and prof["biggest_gap"] is None


def test_gap_is_mark_minus_expected():
    prof = event_profile({"200": 23.0, "400": 52.0})
    row = next(r for r in prof["events"] if r["event"] == "400")
    expected, _ = expected_time("400", {"200": 23.0}, "M")
    assert row["gap"] == pytest.approx(52.0 - expected)


def test_flags_a_clearly_lagging_400():
    # A 22.0 200 sprinter who has only run 56.0
    prof = event_profile({"100": 10.9, "200": 22.0, "400": 56.0})
    assert prof["biggest_gap"] == "400"
    row = next(r for r in prof["events"] if r["event"] == "400")
    assert row["spreads"] >= FLAG_AT and row["expected"] < 52


def test_flags_a_lagging_100():
    prof = event_profile({"100": 12.2, "200": 22.6, "400": 50.0})
    assert prof["biggest_gap"] == "100"


def test_balanced_profile_flags_nothing():
    m = {"200": 23.0}
    m["400"] = expected_time("400", m, "M")[0]
    prof = event_profile(m)
    assert prof["biggest_gap"] is None
    assert any("balanced" in n for n in prof["notes"])


def test_few_races_note():
    prof = event_profile({"100": 10.9, "200": 22.0, "400": 56.0}, races={"400": 1})
    assert any("1 race" in n for n in prof["notes"])


def test_girls_use_their_own_fits():
    m = event_profile({"200": 26.0, "400": 60.0}, "M")["events"]
    f = event_profile({"200": 26.0, "400": 60.0}, "F")["events"]
    assert m[0]["expected"] != f[0]["expected"]


@pytest.mark.parametrize("marks,sex", [({"300": 40.0, "400": 52.0}, "M"), ({"200": -1, "400": 52.0}, "M"),
                                       ({"200": 23.0, "400": 52.0}, "X")])
def test_invalid(marks, sex):
    with pytest.raises(InputError):
        event_profile(marks, sex)
