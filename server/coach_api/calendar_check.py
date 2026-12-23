"""Check every team's saved calendar once a week and note what changed, for a coach to approve.

Runs Tuesdays at 5 PM in the team time zone. The host's scheduler (vercel.json) works in UTC and may start a job
at any minute of its hour, so it calls at 00:00 and 01:00 UTC on Wednesday, and is_check_time() lets through the
one that falls between 5 and 6 PM local time, in summer and winter alike.

A check never changes a meet. It stores what is new (table calendar_checks), and Home and Meets show it.
"""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from . import calendar_import as I
from .coach_inputs import today_local
from .config import settings
from .models import CalendarCheck, TeamCalendar, utcnow

log = logging.getLogger("coach_api")

CHECK_WEEKDAY = 1  # Tuesday
CHECK_HOUR = 17
FRESH = timedelta(hours=6)  # a calendar looked at this recently is not fetched again
MAX_SEEN = 1000


def is_check_time(now: datetime | None = None) -> bool:
    local = (now or datetime.now(timezone.utc)).astimezone(ZoneInfo(settings.team_timezone))
    return local.weekday() == CHECK_WEEKDAY and local.hour == CHECK_HOUR


def _check(db: Session, team_id: int) -> CalendarCheck:
    check = db.get(CalendarCheck, team_id)
    if check is None:
        check = CalendarCheck(team_id=team_id, news=[], seen=[])
        db.add(check)
    return check


def _news(row: dict) -> dict | None:
    """What a calendar row (calendar_import.match) would tell the coach, or None if there is nothing to do."""
    item = {"key": row["key"], "name": row["name"], "date": row["date"], "from": None}
    if row["meet"] is None:
        return {**item, "kind": "new"} if row["suggested"] == "add" else None
    if row["cancelled"]:
        return {**item, "kind": "cancelled", "name": row["meet"]["name"]}
    if "date" in row["changes"]:
        return {**item, "kind": "moved", "name": row["meet"]["name"], "from": row["meet"]["date"]}
    if "name" in row["changes"]:
        return {**item, "kind": "renamed", "from": row["meet"]["name"]}
    return None


def record(db: Session, team_id: int, rows: list[dict]) -> None:
    """Keep what a look at the saved calendar found that no coach has reviewed."""
    check = _check(db, team_id)
    seen = set(check.seen)
    check.news = [n for n in map(_news, rows) if n and n["key"] not in seen]
    check.checked_at, check.error = utcnow(), None


def reviewed(db: Session, team_id: int, keys: list[str]) -> None:
    """A coach has dealt with these rows: don't raise them again unless the calendar changes them."""
    if not keys:
        return
    check = _check(db, team_id)
    check.seen = list(dict.fromkeys([*check.seen, *keys]))[-MAX_SEEN:]
    check.news = [n for n in check.news if n["key"] not in set(keys)]


def _utc(t: datetime) -> datetime:
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)  # SQLite drops the time zone


def _read(url: str, today) -> list[I.Row] | str:
    try:
        return I.read(I.fetch(url), today)[0]
    except I.CalendarError as err:
        return str(err)


def check_all(db: Session) -> None:
    """Look at every saved calendar. One team's problem never stops the others."""
    today, now = today_local(), utcnow()
    last = {c.team_id: c.checked_at for c in db.scalars(select(CalendarCheck)).all()}
    due = [(c.team_id, c.url) for c in db.scalars(select(TeamCalendar)).all()
           if not last.get(c.team_id) or now - _utc(last[c.team_id]) > FRESH]
    db.commit()  # don't hold a database connection while waiting on the calendar site
    with ThreadPoolExecutor(max_workers=4) as pool:
        found = list(pool.map(lambda d: _read(d[1], today), due))
    for (team_id, _), rows in zip(due, found):
        try:
            if isinstance(rows, str):
                check = _check(db, team_id)
                check.checked_at, check.error = utcnow(), rows
            else:
                record(db, team_id, I.match(db, team_id, rows, today))
            db.commit()
        except Exception:  # noqa: BLE001  (the link was removed meanwhile, or a duplicate run got there first)
            db.rollback()
            log.exception("Weekly calendar check failed for team %s", team_id)
