"""Smoke tests for the Streamlit app. Skipped if Streamlit isn't installed."""

from pathlib import Path

import pytest

pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

APP = str(Path(__file__).resolve().parent.parent / "app.py")


def _number(at, label):
    return next(n for n in at.number_input if n.label == label)


def test_predicts_with_a_400_pr():
    at = AppTest.from_file(APP).run()
    _number(at, "Current 400m PR").set_value(52.0)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.value == "52.00" for m in at.metric)
    assert not any(m.label == "Confidence" for m in at.metric)
    assert any("50.30 - 54.00" in md.value for md in at.markdown)
    assert any("80% of real races" in c.value for c in at.caption)


def test_special_time_without_distance_shows_error():
    at = AppTest.from_file(APP).run()
    assert at.selectbox[0].value is None  # no silent 150 default
    _number(at, "Current 400m PR").set_value(52.0)
    _number(at, "Recent Special Endurance Time").set_value(36.5)
    at.button[0].click().run()
    assert not at.exception
    assert any("Choose the special endurance distance" in e.value for e in at.error)


def test_goal_targets_render():
    at = AppTest.from_file(APP).run()
    _number(at, "200m PR").set_value(23.0)
    _number(at, "Current 400m PR").set_value(52.0)
    _number(at, "Goal 400m Time").set_value(51.0)
    at.button[0].click().run()
    assert not at.exception
    assert any("Goal Time Targets" in s.value for s in at.subheader)


def test_girls_option_changes_speed_conversion():
    at = AppTest.from_file(APP).run()
    at.radio[0].set_value("Girls")
    _number(at, "200m PR").set_value(26.5)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.value == f"{26.5 * 2.371 - 2.46:.2f}" for m in at.metric)


def test_200_event_predicts():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("200m").run()
    _number(at, "200m PR").set_value(23.0)
    _number(at, "Most Recent 200m").set_value(23.4)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.label == "Most Likely Race Time for 200m" for m in at.metric)
    assert any("80% of real races" in c.value for c in at.caption)


def test_100_event_predicts():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("100m").run()
    _number(at, "100m PR").set_value(11.2)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.value == "11.20" for m in at.metric)
    assert any("80% of real races" in c.value for c in at.caption)


def test_100_hand_time_and_wind():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("100m").run()
    _number(at, "100m PR").set_value(11.0)
    at.checkbox[0].check()
    _number(at, "Expected wind (m/s, + tailwind, - headwind)").set_value(2.0)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.value == f"{11.24 - 0.10:.2f}" for m in at.metric)


def test_100_wind_aided_pr():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("100m").run()
    _number(at, "100m PR").set_value(10.70)
    _number(at, "100m PR wind (m/s, + tailwind, - headwind)").set_value(4.8)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.value == "10.94" for m in at.metric)
    assert any("wind-aided" in w.value for w in at.warning)


def test_event_profile_shows_biggest_gap():
    at = AppTest.from_file(APP).run()
    _number(at, "100m PR").set_value(10.9)
    _number(at, "200m PR").set_value(22.0)
    _number(at, "Current 400m PR").set_value(56.0)
    at.button[0].click().run()
    assert not at.exception
    assert any(m.label == "Biggest Improvement Opportunity" and m.value == "Special Endurance" for m in at.metric)
    assert sum(m.label == "Biggest Improvement Opportunity" for m in at.metric) == 1


def test_next_season_uses_profile_limiter():
    at = AppTest.from_file(APP).run()
    _number(at, "100m PR").set_value(10.9)
    _number(at, "200m PR").set_value(22.0)
    _number(at, "Current 400m PR").set_value(56.0)
    at.selectbox[1].set_value("Next Season Potential")
    at.button[0].click().run()
    assert not at.exception
    assert any(m.label == "Biggest Improvement Opportunity" and m.value == "Special Endurance" for m in at.metric)


def _text(at, label):
    return next(t for t in at.text_input if t.label == label)


def test_800_page_predicts_from_marks():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("800m").run()
    _text(at, "Best 800m (past 12 months)").set_value("2:05.00")
    _text(at, "Most recent 800m").set_value("2:06.50")
    at.button[0].click().run()
    assert not at.exception
    assert any(m.label == "Most Likely Race Time for 800m" and m.value.startswith("2:") for m in at.metric)
    assert any("Likely range" in md.value for md in at.markdown)


def test_1600_page_shows_equivalents_and_profile():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("1600m").run()
    _text(at, "Best 1600m (past 12 months)").set_value("4:40.00")
    _text(at, "Best 800m (past 12 months)").set_value("2:20.00")
    at.button[0].click().run()
    assert not at.exception
    assert any("Equivalent times" in md.value for md in at.markdown)
    assert any(m.label == "Biggest Improvement Opportunity" for m in at.metric)


def test_unreadable_time_shows_error():
    at = AppTest.from_file(APP).run()
    at.radio[1].set_value("800m").run()
    _text(at, "Best 800m (past 12 months)").set_value("two minutes").run()
    assert any("Couldn't read" in e.value for e in at.error)
