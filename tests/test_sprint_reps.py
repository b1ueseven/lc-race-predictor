from datetime import date, timedelta

import pytest

from racepred.models.baseline_400 import InputError
from racepred.models.model_100 import predict_100
from racepred.models.model_200 import predict_200
from racepred.models.sprint_reps import DISTANCES, MAX_SHIFT, PULL, Rep, expected_time, nudge
from server.coach_api.predictions import MarkIn, WorkoutIn, add_workout_effects, predict_all

TODAY = date(2026, 5, 1)
MARKS = [MarkIn(TODAY - timedelta(days=20), "100m", 11.5), MarkIn(TODAY - timedelta(days=10), "200m", 23.4)]


def workout(kind, dist, times, days=5, **kw):
    return WorkoutIn(TODAY - timedelta(days=days), kind, dist, times, **kw)


def run(*workouts):
    res = predict_all(MARKS, list(workouts), "M", TODAY)
    return {p["event"]: p for p in res["predictions"]}


def test_curve_passes_through_the_races_and_is_ordered():
    for d, t in ((100, 11.0), (200, 22.4), (400, 50.6)):
        assert expected_time(d, 11.0, 22.4, 50.6) == pytest.approx(t)
    times = [expected_time(d, 11.0, 22.4, 50.6) for d in (100, 120, 150, 200, 300, 400)]
    assert times == sorted(times)


@pytest.mark.parametrize("distance", DISTANCES)
def test_fast_rep_helps_both_events(distance):
    fast = Rep(distance, expected_time(distance, 11.5, 23.4, 52.6) * 0.96, hand_timed=False)
    assert predict_100(pr_100=11.5, reps=[fast])["prediction"] < 11.5
    assert predict_200(pr_200=23.4, reps=[fast])["prediction"] < 23.4


def test_short_reps_count_more_for_the_100_and_long_ones_for_the_200():
    assert PULL["100m"][120] > PULL["100m"][150] > PULL["100m"][200] > PULL["100m"][300]
    assert PULL["200m"][120] < PULL["200m"][150] < PULL["200m"][300]


def test_controlled_training_rep_never_slows_but_time_trial_does():
    slow = expected_time(150, 11.5, 23.4, 52.6) * 1.04
    assert nudge("100m", "M", 11.5, 23.4, [Rep(150, slow)])["shift"] == 0
    assert nudge("100m", "M", 11.5, 23.4, [Rep(150, slow, time_trial=True)])["shift"] > 0


@pytest.mark.parametrize("event", ["100m", "200m"])
def test_all_reps_together_stay_under_the_cap(event):
    for factor in (0.93, 1.07):
        reps = [Rep(d, expected_time(d, 11.5, 23.4, 52.6) * factor, True, False) for d in DISTANCES]
        assert abs(nudge(event, "M", 11.5, 23.4, reps)["shift"]) == pytest.approx(MAX_SHIFT[event])


def test_unlikely_rep_is_left_out_with_a_warning():
    got = nudge("200m", "M", 11.5, 23.4, [Rep(150, 14.0)])
    assert got["shift"] == 0 and got["warnings"]


def test_bad_rep_and_reps_alone():
    with pytest.raises(InputError):
        predict_100(pr_100=11.5, reps=[Rep(130, 15.0)])
    with pytest.raises(InputError):
        predict_200(pr_200=23.4, reps=[Rep(150, 0)])
    assert predict_100(reps=[Rep(150, 17.0)]) is None


@pytest.mark.parametrize("kind", ["Special endurance", "Speed endurance", "Acceleration / speed", "Other time trial"])
def test_logged_120_moves_the_100_and_200(kind):
    base, got = run(), run(workout(kind, 120, [13.4, 13.1]))
    for event in ("100m", "200m"):
        assert got[event]["prediction"] < base[event]["prediction"]
        assert any(x.startswith("120 ") and "13.10" in x for x in got[event]["inputs_used"])
    # The likely range moves with the prediction and keeps its width.
    width = lambda p: p["range_high"] - p["range_low"]  # noqa: E731
    assert width(got["100m"]) == pytest.approx(width(base["100m"]), abs=0.021)


@pytest.mark.parametrize("w", [
    workout("Tempo", 150, [16.5]),
    workout("Relay split (practice)", 200, [22.5]),
    workout("Special endurance", 150, [16.5], days=50),
    workout("Special endurance", 150, [16.5], start="Flying"),
    workout("Special endurance", 250, [29.0]),
])
def test_workouts_that_do_not_count(w):
    base, got = run(), run(w)
    assert got["100m"] == base["100m"] and got["200m"] == base["200m"]


def test_hand_timing_and_fastest_rep():
    hand = run(workout("Special endurance", 150, [16.4]))
    fat = run(workout("Special endurance", 150, [16.4], timing="FAT"))
    assert fat["200m"]["prediction"] < hand["200m"]["prediction"]
    # A later, slower session doesn't hide a faster one.
    both = run(workout("Special endurance", 150, [16.4]), workout("Special endurance", 150, [18.5], days=1))
    assert both["200m"] == hand["200m"]


def run_400(*workouts, marks=None):
    marks = marks or [MarkIn(TODAY - timedelta(days=20), "400m", 52.0)]
    return next((p for p in predict_all(marks, list(workouts), "M", TODAY)["predictions"] if p["event"] == "400m"), None)


def test_400_controlled_rep_never_slows_but_time_trial_does():
    base = run_400()
    controlled = run_400(workout("Special endurance", 150, [20.5]))
    assert controlled["prediction"] == base["prediction"]
    assert any("no change" in x for x in controlled["inputs_used"])
    assert run_400(workout("150 time trial", 150, [18.5]))["prediction"] > base["prediction"]


def test_400_fast_rep_counts_even_behind_a_later_controlled_one():
    base, fast = run_400(), workout("Special endurance", 300, [38.0], days=9)
    assert run_400(fast)["prediction"] < base["prediction"]
    assert run_400(workout("Special endurance", 150, [20.5], days=2), fast) == run_400(fast)


def test_400_controlled_rep_alone_makes_no_prediction():
    race_1600 = [MarkIn(TODAY - timedelta(days=20), "1600m", 290.0)]
    assert run_400(workout("Special endurance", 150, [20.5]), marks=race_1600) is None


# ---- effort level ----------------------------------------------------------------

def test_same_time_at_lower_effort_says_more():
    time = expected_time(150, 11.5, 23.4, 52.6)
    shift = {e: nudge("200m", "M", 11.5, 23.4, [Rep(150, time, hand_timed=False, effort=e)])["shift"]
             for e in (1.0, 0.97, 0.95)}
    assert shift[1.0] == pytest.approx(0)
    assert shift[0.95] < shift[0.97] < 0


def test_easier_reps_are_trusted_less():
    # The same all-out equivalent, 4% faster than the marks suggest.
    want = expected_time(150, 11.5, 23.4, 52.6) * 0.96
    shifts = [nudge("200m", "M", 11.5, 23.4, [Rep(150, want / e, hand_timed=False, effort=e)])["shift"]
              for e in (1.0, 0.9, 0.8, 0.75, 0.6)]
    assert shifts[0] < shifts[1] < shifts[2] < 0 and shifts[3] == shifts[4] == 0


def test_only_all_out_effort_can_slow_a_prediction():
    slow = expected_time(150, 11.5, 23.4, 52.6) * 1.04
    at = lambda e, tt=False: nudge("100m", "M", 11.5, 23.4, [Rep(150, slow, tt, False, e)])["shift"]  # noqa: E731
    assert at(1.0) > 0
    assert at(0.99) == 0 and at(0.99, tt=True) == 0


def test_an_easy_rep_does_not_hide_a_better_one():
    fast = Rep(150, expected_time(150, 11.5, 23.4, 52.6) * 0.97, hand_timed=False, effort=1.0)
    easy = Rep(150, 17.0, hand_timed=False, effort=0.6)
    alone = nudge("200m", "M", 11.5, 23.4, [fast])["shift"]
    assert alone < 0
    assert nudge("200m", "M", 11.5, 23.4, [easy, fast])["shift"] == alone


@pytest.mark.parametrize("effort", [0.4, 1.1])
def test_effort_limits(effort):
    with pytest.raises(InputError):
        predict_100(pr_100=11.5, reps=[Rep(150, 17.0, effort=effort)])


def test_effort_moves_the_400_and_replaces_the_original_conversion():
    base = run_400()
    at90 = run_400(workout("Special endurance", 300, [40.0], effort=90))
    at100 = run_400(workout("Special endurance", 300, [38.0], effort=100))
    assert base["prediction"] - 0.40 <= at90["prediction"] < base["prediction"]
    assert any("at 90% effort" in x for x in at90["inputs_used"])
    assert at100["prediction"] > base["prediction"]  # an all-out 38.0 is slow for a 52.0 runner
    # 120s and reps with no effort logged don't use this path.
    assert run_400(workout("Special endurance", 120, [13.0], effort=100)) == base
    unrated = workout("Special endurance", 300, [38.0], days=9)
    easy = workout("Special endurance", 150, [22.0], days=2, effort=70)
    assert run_400(unrated, easy) == run_400(unrated)


def test_effort_alone_makes_no_prediction():
    race_1600 = [MarkIn(TODAY - timedelta(days=20), "1600m", 290.0)]
    assert run_400(workout("Special endurance", 300, [40.0], effort=90), marks=race_1600) is None


# ---- what the athlete page says workouts changed ----------------------------------

def effects(*workouts, marks=None, **kw):
    args = (marks or MARKS, list(workouts), "M", TODAY)
    res = add_workout_effects(predict_all(*args, **kw), *args, **kw)
    return {p["event"]: p for p in res["predictions"]}


def test_effect_is_the_difference_from_no_workouts_and_names_the_workout():
    w = workout("Special endurance", 150, [16.4])
    base, got = run(), effects(w, workout("Tempo", 200, [30.0], days=1))
    for event in ("100m", "200m"):
        assert got[event]["workouts"] == {
            "shift": pytest.approx(got[event]["prediction"] - base[event]["prediction"]),
            "date": w.date.isoformat(), "distance_m": 150, "count": 1}
    assert got["100m"]["workouts"]["shift"] < 0


def test_effect_names_the_biggest_of_several():
    small = workout("Special endurance", 120, [13.25], days=2)
    big = workout("Special endurance", 200, [22.3], days=6)
    got = effects(small, big)["200m"]["workouts"]
    assert got["distance_m"] == 200 and got["count"] == 2


def test_no_effect_line_when_nothing_changed():
    assert all(p["workouts"] is None for p in effects().values())
    assert all(p["workouts"] is None for p in effects(workout("Special endurance", 150, [20.5])).values())
    # Only a flying 30: there's no prediction without it to compare with.
    fly = workout("Flying 30 test", 30, [3.1])
    assert effects(fly, marks=[MarkIn(TODAY, "5000m", 1000, venue="xc")])["100m"]["workouts"] is None


def test_effect_ignores_fatigue_and_covers_flying_30_and_400():
    fly = workout("Flying 30 test", 30, [2.9])
    assert effects(fly)["100m"]["workouts"]["distance_m"] == 30
    marks = [MarkIn(TODAY - timedelta(days=20), "400m", 52.0)]
    rep = workout("Special endurance", 300, [38.0])
    rated = workout("Special endurance", 300, [40.0], effort=90)
    for w in (rep, rated):
        normal, tired = (effects(w, marks=marks, fatigue=f)["400m"]["workouts"] for f in (3, 5))
        assert normal["shift"] < 0 and tired["shift"] == pytest.approx(normal["shift"], abs=0.011)
