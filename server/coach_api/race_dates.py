"""Dates for races pasted from an Athletic.net Event Progress page.

The page gives each athlete's races in order, without dates beside them. It does give two other things:

* A **Meets** list at the bottom: every meet of the season with its date and name.
* A blank table column for each meet the event was run at. The blanks before an athlete's first race survive
  copying (as tabs), so we know which column that first race is in. Blanks after it don't survive.

So a race can be put on a real meet day, near the right one, but usually not with certainty. The date is real only
when a single day fits (`Placed.sure`): the page lists one meet day, or a later paste of the same page has a new
race and one new meet day. Everything else stays marked as estimated.

An estimated race is recognized by its notes (`is_estimated`), so no column had to be added to `marks`.
"""

from __future__ import annotations

import re
from bisect import bisect_left
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta

PREFIX = "Date estimated"
NOTE_MEETS = f"{PREFIX}: put on one of the season's meet days (race order kept, exact meet unknown)"
NOTE_SPREAD = f"{PREFIX}: spread through the season (race order kept, exact date unknown)"

_NO_RACES = re.compile(r"\bthrow(?:s|ers?|ing)?\b|\b(?:pole )?vault\b", re.I)
# Meets most athletes don't go on to. A race is less likely to have been at one.
_POSTSEASON = re.compile(r"\bstate\b|\bnationals?\b|\bchampions\b|\bregionals?\b|\bdistricts?\b", re.I)
POSTSEASON_WEIGHT = 0.4


@dataclass(frozen=True)
class PageMeet:
    day: date
    name: str


@dataclass(frozen=True)
class Placed:
    day: date
    sure: bool = False
    meet: str | None = None


def is_estimated(notes: str | None) -> bool:
    return (notes or "").startswith(PREFIX)


def with_races(meets: list[PageMeet], until: date) -> list[PageMeet]:
    """Meets that have happened and had running events, oldest first."""
    return sorted((m for m in meets if m.day <= until and not _NO_RACES.search(m.name)), key=lambda m: m.day)


def _weight(m: PageMeet) -> float:
    return POSTSEASON_WEIGHT if _POSTSEASON.search(m.name) else 1.0


def spread(n: int, start: date, end: date) -> list[date]:
    """n dates in order, evenly through [start, end]: the k-th of n races sits k/(n+1) of the way."""
    span = (end - start).days
    return [start + timedelta(days=round(span * (k + 1) / (n + 1))) for k in range(n)]


def pick(n: int, meets: list[PageMeet]) -> list[int]:
    """Which of the meets (as indexes) n races in order were most likely at, each at its own meet if there's room."""
    size = len(meets)
    if n >= size:
        return [i * size // n for i in range(n)]
    ends, total = [], 0.0
    for m in meets:
        total += _weight(m)
        ends.append(total)
    out: list[int] = []
    for i in range(n):
        at = bisect_left(ends, total * (i + 0.5) / n)
        at = max(at, out[-1] + 1 if out else 0)
        out.append(min(at, size - (n - i)))
    return out


def column_meet(column: int, columns: int, meets: int) -> int:
    """The likeliest meet (index) for an event's table column, when the event was run at `columns` of the meets."""
    return min(max(round(column * (meets + 1) / (columns + 1)), 1), meets) - 1


def place(n: int, meets: list[PageMeet], window: tuple[date, date],
          first_column: int | None = None, columns: int | None = None) -> list[Placed]:
    """Days for one athlete's n races in one event, in order. meets: the season's, from with_races."""
    if not n:
        return []
    if not meets:
        return [Placed(d) for d in spread(n, *window)]
    if len({m.day for m in meets}) == 1:
        name = meets[0].name if len(meets) == 1 else None
        return [Placed(meets[0].day, True, name)] * n
    if first_column and columns and first_column <= columns <= len(meets):
        first = column_meet(first_column, columns, len(meets))
        rest = meets[first + 1:]
        if rest or n == 1:
            return [Placed(meets[first].day)] + [Placed(rest[i].day) for i in pick(n - 1, rest)]
        return [Placed(meets[first].day)] * n
    return [Placed(meets[i].day) for i in pick(n, meets)]


def settle(races: list, known: Callable, days: list[date], window: tuple[date, date]) -> dict[int, date]:
    """Keep estimated races between the real dates around them.

    races: one athlete's races in one event and season, in the order they were run, each with a `date`.
    known: is this race's date real? Returns {index: new date} for the estimated races that have to move.
    """
    moved: dict[int, date] = {}
    fixed = [i for i, r in enumerate(races) if known(r)]
    for a, b in zip([None, *fixed], [*fixed, None]):
        lo = races[a].date if a is not None else None
        hi = races[b].date if b is not None else None
        run = list(range(0 if a is None else a + 1, len(races) if b is None else b))
        if not run or (lo is not None and hi is not None and lo > hi):
            continue  # nothing between, or the real dates disagree with the page's order: leave it alone
        now = [races[i].date for i in run]
        if now == sorted(now) and (lo is None or now[0] > lo) and (hi is None or now[-1] < hi):
            continue
        free = [d for d in days if (lo is None or d > lo) and (hi is None or d < hi)]
        if free:
            new = [free[i] for i in pick(len(run), [PageMeet(d, "") for d in free])]
        else:
            new = spread(len(run), lo or min(window[0], hi or window[0]), hi or max(window[1], lo or window[1]))
        moved.update({i: d for i, d in zip(run, new) if races[i].date != d})
    return moved
