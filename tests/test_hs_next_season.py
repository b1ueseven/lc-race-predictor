import datetime as dt

from racepred.models import hs_next_season as ns
from server.coach_api.predictions import MarkIn, predict_all


def _p(res, event):
    return next((p for p in res["predictions"] if p["event"] == event), None)


def test_weights_ship_with_the_package():
    w = ns.load_weights()
    for event in ("800m", "1600m"):
        for sex in ("M", "F"):
            assert set(w[event][sex]) == {"xc", "prev", "prev_xc"}
            for m in w[event][sex].values():
                assert m["lo"] < 0 < m["hi"]


def test_target_season():
    assert ns.target_season(dt.date(2026, 12, 17)) == 2027
    assert ns.target_season(dt.date(2027, 2, 10)) == 2027
    assert ns.target_season(dt.date(2027, 4, 1)) == 2028  # spring started: next spring
    assert ns.target_season(dt.date(2026, 9, 1)) == 2027


def test_xc_only_athlete_gets_800_and_1600():
    xc = [MarkIn(dt.date(2026, 10, 1), "5000m", 1000.0, venue="xc"),
          MarkIn(dt.date(2026, 11, 7), "5000m", 950.0, venue="xc"),
          MarkIn(dt.date(2025, 10, 1), "5000m", 900.0, venue="xc")]  # an older fall is ignored
    res = predict_all(xc, [], "M", dt.date(2026, 12, 17), "Next Season Potential")
    w = ns.load_weights()
    for event in ("800m", "1600m"):
        p = _p(res, event)
        a, b = w[event]["M"]["xc"]["w"]
        assert abs(p["prediction"] - round(a + b * 950.0, 2)) < 0.01
        assert p["range_low"] < p["prediction"] < p["range_high"]
        assert p["warnings"]  # cross country alone: wider range
    assert 240 < _p(res, "1600m")["prediction"] < 300  # a 15:50 5K boy runs about 4:20-4:40
    assert not res["errors"]
    assert "100m or 200m" in res["notes"][-1]


def test_last_spring_and_xc_are_both_used_and_6k_converts():
    marks = [MarkIn(dt.date(2026, 5, 1), "1600m", 300.0),
             MarkIn(dt.date(2026, 10, 1), "6000m", 1250.0, venue="xc")]
    p = _p(predict_all(marks, [], "F", dt.date(2027, 1, 5), "Next Season Potential"), "1600m")
    a, b, c = ns.load_weights()["1600m"]["F"]["prev_xc"]["w"]
    assert abs(p["prediction"] - round(a + b * 300.0 + c * ns.xc_5k("6000m", 1250.0), 2)) < 0.01
    assert any("Spring 2026" in u for u in p["inputs_used"])
    assert any("Fall 2026" in u for u in p["inputs_used"])


def test_nothing_to_go_on_gives_no_prediction():
    marks = [MarkIn(dt.date(2026, 5, 1), "400m", 55.0)]
    res = predict_all(marks, [], "M", dt.date(2026, 12, 17), "Next Season Potential")
    assert _p(res, "800m") is None and _p(res, "1600m") is None


def test_unsupported_types_are_notes_not_errors():
    marks = [MarkIn(dt.date(2026, 5, 1), "100m", 11.5), MarkIn(dt.date(2026, 5, 2), "800m", 125.0)]
    res = predict_all(marks, [], "M", dt.date(2026, 6, 1), "Championship/Tapered")
    assert not res["errors"]
    assert _p(res, "100m") and _p(res, "800m") is None
    assert "800m or 1600m" in res["notes"][-1]


def test_settings_say_which_amounts_are_estimates():
    marks = [MarkIn(dt.date(2026, 5, 1), "200m", 23.5), MarkIn(dt.date(2026, 5, 2), "400m", 52.0)]
    notes = lambda *a: " ".join(predict_all(marks, [], "M", dt.date(2026, 5, 10), *a)["notes"])  # noqa: E731
    assert notes() == ""  # nothing added, nothing to explain
    taper, tired, spring = notes("Championship/Tapered"), notes("Current Fitness", 5), notes("Next Season Potential")
    assert "0.15 in the 200m and 0.30 in the 400m" in taper and "estimates" in taper
    assert "slower by" in tired and "0.24 in the 200m and 0.50 in the 400m" in tired and "estimates" in tired
    assert "not a limit" in spring and "estimate" in spring and "800m and 1600m come" not in spring
    assert "takes 0.90 seconds off" in spring  # balanced: profile.NEXT_SEASON_GAIN_400


def test_events_without_a_model_are_named():
    marks = [MarkIn(dt.date(2026, 5, 1), "300mH", 40.5), MarkIn(dt.date(2026, 5, 1), "110mH", 15.8),
             MarkIn(dt.date(2026, 5, 2), "mile", 290.0), MarkIn(dt.date(2026, 4, 2), "200m", 23.9),
             MarkIn(dt.date(2025, 10, 1), "5000m", 1000.0, venue="xc"), MarkIn(dt.date(2024, 5, 1), "3200m", 640.0)]
    assert predict_all(marks, [], "M", dt.date(2026, 5, 10))["unpredicted"] == ["110mH", "300mH"]
