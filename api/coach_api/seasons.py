"""Seasons: one per school year, Aug 1 - Jul 31 (fall XC, winter indoor, spring track)."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Season

SEASON_START_MONTH = 8


def season_bounds(d: date) -> tuple[str, date, date]:
    start_year = d.year if d.month >= SEASON_START_MONTH else d.year - 1
    name = f"{start_year}-{str(start_year + 1)[-2:]}"
    return name, date(start_year, SEASON_START_MONTH, 1), date(start_year + 1, SEASON_START_MONTH - 1, 31)


def season_for(db: Session, team_id: int, d: date) -> Season:
    """The team's season containing date d, created if it doesn't exist yet."""
    name, start, end = season_bounds(d)
    season = db.scalar(select(Season).where(Season.team_id == team_id, Season.name == name))
    if season is None:
        season = Season(team_id=team_id, name=name, start_date=start, end_date=end)
        db.add(season)
        db.flush()
    return season
