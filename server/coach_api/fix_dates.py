"""Races whose dates are estimates, and putting the real ones in, many at a time.

Estimated dates come from Athletic.net season pages and from races pasted without a date (race_dates.py). A coach
replaces them by pasting a meet's results (meet_results.py), or by picking races from a list and the meet they
were at. Giving one race its real date can leave an athlete's other estimated races on the wrong side of it, so
those are moved to keep the order they were run in (KeepOrder).
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import race_dates
from .models import Athlete, Mark, Meet, Season, SeasonPage
from .race_dates import PageMeet, is_estimated
from .seasons import label, season_bounds, school_year

MAX_AT_ONCE = 2000


def season_days(season: Season) -> tuple[date, date]:
    """The days a race can fall on in this season. An indoor meet in March is still indoor (seasons.py)."""
    y = school_year(season.start_date)
    return date(y, 8, 1), date(y + 1, 7, 31)


def season_meets(db: Session, season: Season, today: date) -> list[dict]:
    """The season's meets up to today, from the team's Meets page and from pasted season pages, newest first."""
    first, last = season_days(season)
    found: dict[tuple[date, str], str] = {}
    pages = db.scalars(select(SeasonPage).where(SeasonPage.season_id == season.id)).all()
    listed = [(date.fromisoformat(d), name) for p in pages for d, name in p.meets]
    own = db.execute(select(Meet.date, Meet.name).where(
        Meet.team_id == season.team_id, Meet.venue == season.kind, Meet.date >= first, Meet.date <= last))
    for d, name in [*[(d, n) for d, n in own], *listed]:
        if d <= today:
            found.setdefault((d, " ".join(name.lower().split())), name)
    return [{"date": d.isoformat(), "name": name} for (d, _), name in sorted(found.items(), reverse=True)]


class KeepOrder:
    """Remember the order of some races before their dates change; after() moves estimated ones to match it."""

    def __init__(self, db: Session, marks: list[Mark], today: date):
        self.db, self.today = db, today
        keys = {(m.athlete_id, m.season_id, m.event, m.kind) for m in marks}
        self.groups: dict[tuple, list[Mark]] = defaultdict(list)
        if keys:
            rows = db.scalars(select(Mark).where(Mark.athlete_id.in_({k[0] for k in keys}),
                                                 Mark.season_id.in_({k[1] for k in keys})).order_by(Mark.date, Mark.id))
            for m in rows:
                key = (m.athlete_id, m.season_id, m.event, m.kind)
                if key in keys:
                    self.groups[key].append(m)

    def after(self) -> None:
        about: dict[int, tuple[list[date], tuple[date, date]]] = {}
        for (_, season_id, _, _), rows in self.groups.items():
            if not any(is_estimated(m.notes) for m in rows):
                continue
            if season_id not in about:
                s = self.db.get(Season, season_id)
                meets = [PageMeet(date.fromisoformat(m["date"]), m["name"]) for m in season_meets(self.db, s, self.today)]
                about[season_id] = ([*dict.fromkeys(m.day for m in race_dates.with_races(meets, self.today))],
                                    (s.start_date, max(s.start_date, min(s.end_date, self.today))))
            days, window = about[season_id]
            for i, d in race_dates.settle(rows, lambda m: not is_estimated(m.notes), days, window).items():
                rows[i].date = d


def give_date(m: Mark, day: date, meet: str | None) -> None:
    """The race's real date (and meet, when it had none)."""
    m.date = day
    m.meet = m.meet or (meet or None)
    if is_estimated(m.notes):
        m.notes = None


def _estimated(db: Session, team_id: int):
    return (select(Mark, Athlete).join(Athlete, Athlete.id == Mark.athlete_id)
            .where(Athlete.team_id == team_id, Mark.notes.startswith(race_dates.PREFIX)))


def overview(db: Session, team_id: int, season_id: int | None, today: date) -> dict:
    """Seasons with estimated dates (newest first), and one season's races and meets."""
    rows = db.execute(_estimated(db, team_id).order_by(Athlete.last_name, Athlete.first_name, Mark.event, Mark.date,
                                                       Mark.id)).all()
    count: dict[int, int] = defaultdict(int)
    for m, _ in rows:
        count[m.season_id] += 1
    seasons = db.scalars(select(Season).where(Season.id.in_(list(count))).order_by(Season.start_date.desc())).all()
    chosen = next((s for s in seasons if s.id == season_id), seasons[0] if seasons else None)
    return {
        "total": len(rows),
        "seasons": [{"id": s.id, "label": label(s), "races": count[s.id]} for s in seasons],
        "season_id": chosen.id if chosen else None,
        "meets": season_meets(db, chosen, today) if chosen else [],
        "races": [{"id": m.id, "athlete_id": a.id, "name": a.name, "sex": a.sex, "event": m.event, "kind": m.kind,
                   "venue": m.venue, "mark": m.mark, "hand_timed": m.hand_timed, "date": m.date.isoformat()}
                  for m, a in rows if chosen and m.season_id == chosen.id],
    }


def set_date(db: Session, team_id: int, mark_ids: list[int], day: date, meet: str | None, today: date) -> list[int]:
    """Give these races one real date. Returns the athletes changed. Raises ValueError when it can't be right."""
    if len(mark_ids) > MAX_AT_ONCE:
        raise ValueError(f"Choose at most {MAX_AT_ONCE:,} races at a time.")
    rows = db.execute(_estimated(db, team_id).where(Mark.id.in_(mark_ids))).all()
    if len(rows) != len(set(mark_ids)):
        raise ValueError("Some of those races have changed since the page loaded. Reload the page and try again.")
    if day > today:
        raise ValueError("That date is in the future.")
    for season in db.scalars(select(Season).where(Season.id.in_({m.season_id for m, _ in rows}))):
        first, last = season_days(season)
        if not first <= day <= last:
            raise ValueError(f"{day.month}/{day.day}/{day.year} isn't in the {label(season_bounds(school_year(season.start_date), season.kind)[0])} season.")
    order = KeepOrder(db, [m for m, _ in rows], today)
    for m, _ in rows:
        give_date(m, day, meet)
    order.after()
    db.flush()
    return sorted({a.id for _, a in rows})
