"""Seasons: cross country, indoor and outdoor, each school year.

A race goes in the season of its venue (an XC race in cross country, an
indoor race in indoor, an outdoor race in outdoor) for the school year
it falls in (Aug 1 - Jul 31), so an indoor meet in March still counts as
indoor. Workouts, mileage and prediction snapshots have no venue, so they
go by date: Aug 1-Dec 9 cross country, Dec 10-Feb indoor, Mar-Jul outdoor.
The web app's Log a Race form follows the same dates (web/lib/format.ts, venueForDate).
"""

from __future__ import annotations

import calendar
from datetime import date

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .models import Season, TeamSeasonChoice

INDOOR_START_DAY = 10  # December day the indoor season takes over from cross country
KINDS = ("xc", "indoor", "outdoor")
KIND_NAMES = {"xc": "Cross Country", "indoor": "Indoor", "outdoor": "Outdoor"}
VENUE_KIND = {"xc": "xc", "indoor": "indoor", "outdoor": "outdoor"}


def school_year(d: date) -> int:
    """The calendar year the school year starts in (Aug 1)."""
    return d.year if d.month >= 8 else d.year - 1


def kind_by_date(d: date) -> str:
    if 8 <= d.month <= 11 or (d.month == 12 and d.day < INDOOR_START_DAY):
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


DISPLAY_KIND = {"Outdoor": "Outdoor Track", "Indoor": "Indoor Track"}


def label(season_or_name) -> str:
    """Display name: "2026 Cross Country", "2026-27 Indoor Track", "2027 Outdoor Track".

    Stored names ("2027 Outdoor") stay as they are; only the display changes.
    """
    name = season_or_name if isinstance(season_or_name, str) else season_or_name.name
    year, _, kind = name.partition(" ")
    return f"{year} {DISPLAY_KIND.get(kind, kind)}" if kind else name


def get_or_create(db: Session, team_id: int, kind: str, year: int) -> Season:
    """The team's season of this kind in school year `year` (the year it starts in, Aug 1)."""
    if kind not in KINDS:
        raise ValueError("Season must be cross country, indoor or outdoor.")
    name, start, end = season_bounds(year, kind)
    season = db.scalar(select(Season).where(Season.team_id == team_id, Season.name == name))
    if season is None:
        try:
            with db.begin_nested():
                season = Season(team_id=team_id, name=name, kind=kind, start_date=start, end_date=end)
                db.add(season)
        except IntegrityError:  # another coach's request made it a moment ago
            season = db.scalar(select(Season).where(Season.team_id == team_id, Season.name == name))
            if season is None:
                raise
    return season


def chosen_season(db: Session, team_id: int) -> Season | None:
    """The season a coach picked as the team's current one, or None for automatic."""
    row = db.get(TeamSeasonChoice, team_id)
    if row is None or row.current_season_id is None:
        return None
    season = db.get(Season, row.current_season_id)
    return season if season is not None and season.team_id == team_id else None


def current_season(db: Session, team_id: int, today: date) -> Season:
    """The team's working season: the one a coach picked, else the one today falls in."""
    return chosen_season(db, team_id) or season_for(db, team_id, today)


def set_current(db: Session, team_id: int, season_id: int | None) -> None:
    row = db.get(TeamSeasonChoice, team_id)
    if row is None:
        row = TeamSeasonChoice(team_id=team_id)
        db.add(row)
    row.current_season_id = season_id
    db.flush()


def addable(today: date) -> list[dict]:
    """Seasons a coach can add: from four school years back to next school year, newest first."""
    y = school_year(today)
    out = []
    for year in range(y + 1, y - 5, -1):
        for kind in ("outdoor", "indoor", "xc"):
            name, start, end = season_bounds(year, kind)
            out.append({"kind": kind, "year": year, "name": name, "label": label(name),
                        "start_date": start, "end_date": end})
    return out


def season_for(db: Session, team_id: int, d: date, venue: str | None = None) -> Season:
    """The team's season for something on date d (a race's venue decides its season), created if needed."""
    kind = VENUE_KIND[venue] if venue else kind_by_date(d)
    return get_or_create(db, team_id, kind, school_year(d))
