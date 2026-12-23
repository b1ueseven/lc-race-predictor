"""Event groups: Sprints, Mid Distance, Distance and Hurdles.

An athlete's group fills in from the races they run most, unless a coach picks
one. A coach can also add a second group (tables: athletes.event_group for the
pick, athlete_second_groups for the second).

Automatic rule, on races (not relay splits) in the year up to the athlete's
latest one:

* Hurdles: any hurdle race. Sprints: flat races up to 400m. Mid Distance: 500m
  to 1000m. Distance: 3000m and up, and steeplechase.
* The 1500, 1600 and mile go with whichever the athlete races more, the
  500-1000m events or the 3000m and up. When that's even (often a
  1600-only runner), cross country runners count as Distance, others as Mid Distance.
* The group with the most races wins. A tie goes to the more recent one, then
  to the more specialized (Hurdles, Mid Distance, Distance, Sprints).
* Cross country races decide the group only for athletes with no track races
  in that year, since most 800m runners also run cross country.

The group column used to be free text, so what a coach typed is read, never
rewritten: "400" is Sprints, "Sprints/Hurdles" is both, a bare "1600" (which
could be either) goes by races, and anything else ("Throws") is kept as typed.
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .events import EVENTS, parse_event
from .models import Athlete, AthleteSecondGroup, Mark

SPRINTS, MID, DISTANCE, HURDLES = "Sprints", "Mid Distance", "Distance", "Hurdles"
GROUPS = (SPRINTS, MID, DISTANCE, HURDLES)
_TIE_ORDER = (HURDLES, MID, DISTANCE, SPRINTS)
WINDOW_DAYS = 365
_EITHER = "either"  # the 1500, 1600 and mile

_WORDS = (  # first match wins
    (r"hurdle", HURDLES),
    (r"mid|half.?mil", MID),
    (r"sprint|dash", SPRINTS),
    (r"distance|cross.?country|\bxc\b|steeple", DISTANCE),
)


@dataclass(frozen=True)
class Group:
    """An athlete's group as shown. picked: a coach chose it (else it comes from their races)."""
    primary: str | None = None
    second: str | None = None
    picked: bool = False
    auto: str | None = None  # what their races say, whether or not a coach picked
    races: int = 0  # races in the year up to their latest one

    @property
    def all(self) -> list[str]:
        return [g for g in (self.primary, self.second) if g]

    @property
    def label(self) -> str | None:
        return " / ".join(self.all) or None


def of_event(code: str) -> str | None:
    """The group an event belongs to, or "either" for the 1500, 1600 and mile."""
    if code not in EVENTS:
        return None
    _name, metres, family = EVENTS[code]
    if family == "hurdles":
        return HURDLES
    if metres <= 400:
        return SPRINTS
    if metres <= 1000:
        return MID
    return _EITHER if metres < 2000 else DISTANCE


def last_year(races) -> list:
    """Races (not relay splits) in the year up to the athlete's latest one."""
    races = [r for r in races if r.kind == "race"]
    if not races:
        return []
    start = max(r.date for r in races) - timedelta(days=WINDOW_DAYS)
    return [r for r in races if r.date >= start]


def automatic(races) -> str | None:
    """The group an athlete's races put them in. races: objects with date, event, venue and kind."""
    races = last_year(races)
    track = [(of_event(r.event), r.date) for r in races if r.venue != "xc" and of_event(r.event)]
    runs_xc = any(r.venue == "xc" for r in races)
    if not track:
        return DISTANCE if runs_xc else None
    counts = Counter(g for g, _ in track)
    if counts[MID] != counts[DISTANCE]:
        either = MID if counts[MID] > counts[DISTANCE] else DISTANCE
    else:
        either = DISTANCE if runs_xc else MID
    days = defaultdict(list)
    for g, day in track:
        days[either if g == _EITHER else g].append(day)
    return max(days, key=lambda g: (len(days[g]), max(days[g]), -_TIE_ORDER.index(g)))


def read_typed(text: str | None) -> tuple[list[str], str | None]:
    """What a coach typed or picked -> (known groups, text to keep as typed when none is known)."""
    text = (text or "").strip()
    if not text:
        return [], None
    found: list[str] = []
    either = False
    for part in re.split(r"[/,&+;]|\band\b", text, flags=re.I):
        part = part.strip()
        if not part:
            continue
        group = next((g for pattern, g in _WORDS if re.search(pattern, part, re.I)), None)
        if group is None:
            try:
                group = of_event(parse_event(part)[0])
            except ValueError:
                group = None
        if group == _EITHER:
            either = True
        elif group and group not in found:
            found.append(group)
    return found[:2], None if found or either else text


def resolve(typed: str | None, second: str | None, races) -> Group:
    found, other = read_typed(typed)
    auto = automatic(races)
    primary = found[0] if found else other or auto
    second = second or (found[1] if len(found) > 1 else None)
    return Group(primary, second if second != primary else None, bool(found or other), auto,
                 len(last_year(races)))


def for_athletes(db: Session, athletes: list[Athlete], marks=None) -> dict[int, Group]:
    """Every athlete's group. marks: the athletes' races, when the caller has already loaded them."""
    ids = [a.id for a in athletes]
    if not ids:
        return {}
    if marks is None:
        marks = db.execute(select(Mark.athlete_id, Mark.date, Mark.event, Mark.venue, Mark.kind)
                           .where(Mark.athlete_id.in_(ids), Mark.kind == "race")).all()
    races = defaultdict(list)
    for m in marks:
        races[m.athlete_id].append(m)
    seconds = dict(db.execute(select(AthleteSecondGroup.athlete_id, AthleteSecondGroup.event_group)
                              .where(AthleteSecondGroup.athlete_id.in_(ids))).all())
    return {a.id: resolve(a.event_group, seconds.get(a.id), races[a.id]) for a in athletes}


def for_athlete(db: Session, a: Athlete) -> Group:
    return for_athletes(db, [a])[a.id]


def set_second(db: Session, athlete_id: int, group: str | None) -> None:
    row = db.get(AthleteSecondGroup, athlete_id)
    if group is None:
        if row is not None:
            db.delete(row)
    elif row is None:
        db.add(AthleteSecondGroup(athlete_id=athlete_id, event_group=group))
    else:
        row.event_group = group
