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
    assert prof["biggest_gap"] == "400" and prof["limiter"] == "Special Endurance"
    row = next(r for r in prof["events"] if r["event"] == "400")
    assert row["spreads"] >= FLAG_AT and row["expected"] < 52


def test_flags_a_lagging_100():
    prof = event_profile({"100": 12.2, "200": 22.6, "400": 50.0})
    assert prof["biggest_gap"] == "100" and prof["limiter"] == "Top-End Speed"


def test_balanced_profile_flags_nothing():
    m = {"200": 23.0}
    m["400"] = expected_time("400", m, "M")[0]
    prof = event_profile(m)
    assert prof["biggest_gap"] is None and prof["limiter"] == "Balanced"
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


def test_next_season_gain_override():
    from racepred.models.baseline_400 import predict_400
    base = predict_400(None, None, 52.0, None, None, None, None, 3, "Current Fitness")["prediction"]
    nxt = predict_400(None, None, 52.0, None, None, None, None, 3, "Next Season Potential",
                      next_season_gain=1.10)["prediction"]
    assert base - nxt == pytest.approx(1.10)


def test_middle_distance_events_in_profile():
    prof = event_profile({"400": 56.0, "800": 125.0, "1600": 300.0, "3200": 640.0}, "M")
    assert {r["event"] for r in prof["events"]} == {"400", "800", "1600", "3200"}
    slow_1600 = event_profile({"800": 120.0, "1600": 320.0}, "M")
    assert slow_1600["biggest_gap"] == "1600"
    assert slow_1600["limiter"] == "Aerobic Power"


def test_800_behind_is_special_endurance_but_keeps_its_next_season_gain():
    from racepred.insight.profile import NEXT_SEASON_GAIN_400
    prof = event_profile({"400": 52.0, "800": 140.0}, "M")
    assert prof["biggest_gap"] == "800" and prof["limiter"] == "Special Endurance"
    assert NEXT_SEASON_GAIN_400["800"] == 0.90 and NEXT_SEASON_GAIN_400["400"] == 1.10


def test_400_label_depends_on_which_side_it_lags():
    sprinter = event_profile({"200": 23.0, "400": 56.0}, "M")
    assert sprinter["biggest_gap"] == "400" and sprinter["behind"] == "shorter"
    assert sprinter["limiter"] == "Special Endurance"
    miler = event_profile({"400": 60.0, "800": 125.0, "1600": 270.0}, "M")
    assert miler["biggest_gap"] == "400" and miler["behind"] == "longer"
    assert miler["limiter"] == "Speed Endurance"
    # An 800 stays Special Endurance whichever side it lags.
    assert event_profile({"400": 52.0, "800": 140.0}, "M")["limiter"] == "Special Endurance"
    assert event_profile({"800": 135.0, "1600": 265.0}, "M")["limiter"] == "Special Endurance"
