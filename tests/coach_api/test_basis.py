"""What each prediction is based on: how many races, and how long ago the last one was."""

from datetime import date, timedelta

from coach_api.predictions import MarkIn, less_certain, predict_all

TODAY = date(2026, 5, 20)


def m(days, event, mark, **kw):
    return MarkIn(TODAY - timedelta(days=days), event, mark, **kw)


def basis(marks, kind="Current Fitness"):
    return {p["event"]: p["basis"] for p in predict_all(marks, [], "M", TODAY, kind)["predictions"]}


def test_counts_races_in_the_event_in_the_past_year():
    got = basis([m(400, "400m", 55.0), m(40, "400m", 53.0), m(12, "400m", 52.5, estimated=True), m(3, "400m", 51.9, kind="relay_split")])
    assert got["400m"] == {"races": 2, "own_event": True, "days": 12, "estimated": True}


def test_an_event_never_raced_counts_the_races_it_is_estimated_from():
    got = basis([m(30, "100m", 11.5), m(10, "200m", 23.4), m(2, "3200m", 640.0)])
    assert got["400m"] == {"races": 2, "own_event": False, "days": 10, "estimated": False}
    assert got["800m"] == {"races": 1, "own_event": False, "days": 2, "estimated": False}


def test_the_1500_and_mile_count_for_the_1600():
    got = basis([m(30, "1500m", 270.0), m(8, "mile", 288.0)])
    assert got["1600m"]["races"] == 2 and got["1600m"]["own_event"]


def test_a_relay_split_alone_is_not_a_race():
    assert basis([m(5, "400m", 51.9, kind="relay_split")])["400m"] is None


def test_lists_mark_predictions_with_fewer_than_two_races_in_the_event():
    marks = [m(30, "400m", 53.0), m(12, "400m", 52.5), m(10, "200m", 23.4)]
    preds = {p["event"]: p for p in predict_all(marks, [], "M", TODAY)["predictions"]}
    assert not less_certain(preds["400m"])
    assert less_certain(preds["200m"])  # one race
    assert less_certain(preds["100m"])  # none, so it comes from the 200 and 400
