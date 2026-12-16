"""Seasons: cross country, indoor and outdoor, each school year.

A race goes in the season of its venue (an XC race in cross country, an
indoor race in indoor, an outdoor race in outdoor) for the school year
it falls in (Aug 1 - Jul 31), so an indoor meet in March still counts as
indoor. Workouts, mileage and prediction snapshots have no venue, so they
go by date: Aug-Nov cross country, Dec-Feb indoor, Mar-Jul outdoor.
"""

from __future__ import annotations

import calendar
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Season

KINDS = ("xc", "indoor", "outdoor")
KIND_NAMES = {"xc": "Cross Country", "indoor": "Indoor", "outdoor": "Outdoor"}
VENUE_KIND = {"xc": "xc", "indoor": "indoor", "outdoor": "outdoor"}


def school_year(d: date) -> int:
    """The calendar year the school year starts in (Aug 1)."""
    return d.year if d.month >= 8 else d.year - 1


def kind_by_date(d: date) -> str:
    if 8 <= d.month <= 11:
        return "xc"
    if d.month in (12, 1, 2):
        return "indoor"
    return "outdoor"


def season_bounds(year: int, kind: str) -> tuple[str, date, date]:
    if kind == "xc":
        return f"{year} {KIND_NAMES[kind]}", date(year, 8, 1), date(year, 11, 30)
    if kind == "indoor":
        feb_end = calendar.monthrange(year + 1, 2)[1]
        return f"{year}-{str(year + 1)[-2:]} {KIND_NAMES[kind]}", date(year, 12, 1), date(year + 1, 2, feb_end)
    return f"{year + 1} {KIND_NAMES[kind]}", date(year + 1, 3, 1), date(year + 1, 7, 31)


def season_for(db: Session, team_id: int, d: date, venue: str | None = None) -> Season:
    """The team's season for something on date d (a race's venue decides its season), created if needed."""
    kind = VENUE_KIND[venue] if venue else kind_by_date(d)
    name, start, end = season_bounds(school_year(d), kind)
    season = db.scalar(select(Season).where(Season.team_id == team_id, Season.name == name))
    if season is None:
        season = Season(team_id=team_id, name=name, kind=kind, start_date=start, end_date=end)
        db.add(season)
        db.flush()
    return season
