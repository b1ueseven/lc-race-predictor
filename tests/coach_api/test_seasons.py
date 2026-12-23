"""Which season a date falls in (web/lib/format.ts venueForDate uses the same dates)."""

from datetime import date

import pytest

from coach_api.athlete_import import parse
from coach_api.seasons import kind_by_date


@pytest.mark.parametrize("day, kind", [
    (date(2026, 8, 1), "xc"), (date(2026, 12, 9), "xc"),
    (date(2026, 12, 10), "indoor"), (date(2028, 2, 29), "indoor"),
    (date(2027, 3, 1), "outdoor"), (date(2027, 7, 31), "outdoor"),
])
def test_season_by_date(day, kind):
    assert kind_by_date(day) == kind


def test_early_december_track_race_still_imports_as_indoor():
    """Cross country runs to Dec 9 for the calendar, but an undated-venue track race then is an indoor one."""
    races, _ = parse("12/5/2026, 400m, 52.31, Holiday Open", date(2026, 12, 20))
    assert [r.venue for r in races] == ["indoor"]
