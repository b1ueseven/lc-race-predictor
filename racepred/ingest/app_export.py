"""Add the coach app's teams to the high school data the models are fitted on.

Reads the de-identified export (server/coach_api/training.py: a folder, or the zip a head coach set as
the model owner downloads) and merges its races into what racepred.validation.hs_seasons.load returned
from the Athletic.net season pages. Teams that opted out are never in the export.

**A race counts once.** A school can be both in the pasted season pages and on the app, or on the app
twice, and the export has no names to compare. So results are compared instead:

1. An app athlete and one already loaded are taken as the same person when they share MIN_SHARED or more
   identical results (sex, event, year and time) that make up half of the shorter list.
2. When enough of a team's athletes match one loaded team, the two are the same school: the app team takes
   that team's id, so "leave one team out" really leaves the school out. Its remaining athletes are then
   matched on fewer shared results, because the pool is one school instead of all of them.
3. A matched athlete keeps one copy of each event and year: the one with more races, and on a tie the
   app's, whose dates are real.

Left out, as on the season pages: relay legs, indoor races, and hurdles and other events the models
don't use. Workouts are in the export but nothing is fitted on them yet.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

from racepred.validation.hs_seasons import usable
from server.coach_api.predictions import MarkIn

MIN_SHARED = 3        # identical results that make two athletes the same person, across all teams
SAME_SCHOOL = 5       # matched athletes that make two teams the same school...
SAME_SCHOOL_SHARE = 0.5  # ...or this share of the smaller team (at least 2 athletes)


@dataclass
class Merged:
    """What one app team added."""
    team: str
    same_school: bool  # already in the data
    athletes: int
    matched: int       # athletes already in the data
    races: int         # usable races in the export
    added: int         # change in the number of races after dropping duplicates


def read(path: Path) -> dict[str, dict[str, tuple[str, list[MarkIn]]]]:
    """team key -> athlete key -> (sex, races), from an export folder or zip."""
    path = Path(path)
    if path.is_dir():
        text = (path / "marks.csv").read_text()
    else:
        with zipfile.ZipFile(path) as z:
            text = z.read("marks.csv").decode()
    rows = csv.DictReader(io.StringIO(text))
    if "team_key" not in (rows.fieldnames or ()):
        raise ValueError("This export has no team_key column. Make a new one with the current app.")
    teams: dict[str, dict[str, tuple[str, list[MarkIn]]]] = defaultdict(dict)
    for r in rows:
        if r["kind"] != "race" or r["venue"] == "indoor" or r["sex"] not in ("M", "F"):
            continue
        xc, mark = r["venue"] == "xc", float(r["mark"])
        if not usable(("xc:" if xc else "") + r["event"], mark):
            continue
        m = MarkIn(dt.date.fromisoformat(r["date"]), r["event"], mark, venue="xc" if xc else "outdoor",
                   hand_timed=r["hand_timed"] == "1")
        m.converted = False
        teams[r["team_key"]].setdefault(r["athlete_key"], (r["sex"], []))[1].append(m)
    return teams


def _result(sex: str, m: MarkIn) -> tuple:
    return sex, m.venue == "xc", m.event, m.date.year, round(m.mark, 2)


def _pairs(new: dict, pool: dict, min_shared: int) -> dict[str, str]:
    """new athlete -> pool athlete, one to one, most shared results first. Values are result Counters."""
    where = defaultdict(set)
    for aid, results in pool.items():
        for r in results:
            where[r].add(aid)
    found = []
    for aid, results in new.items():
        for other in {o for r in results for o in where.get(r, ())}:
            shared = sum((results & pool[other]).values())
            if shared >= min_shared and 2 * shared >= min(sum(results.values()), sum(pool[other].values())):
                found.append((-shared, aid, other))
    out, taken = {}, set()
    for _, aid, other in sorted(found):
        if aid not in out and other not in taken:
            out[aid] = other
            taken.add(other)
    return out


def _one_copy(old: list[MarkIn], new: list[MarkIn]) -> list[MarkIn]:
    groups: dict[tuple, tuple[list, list]] = defaultdict(lambda: ([], []))
    for i, marks in enumerate((old, new)):
        for m in marks:
            groups[(m.venue, m.event, m.date.year)][i].append(m)
    return sorted((m for a, b in groups.values() for m in (b if len(b) >= len(a) else a)), key=lambda m: m.date)


def merge(hist: dict, info: dict, path: Path) -> tuple[dict, dict, list[Merged]]:
    """(hist, info) with the export's teams added, and what each one added. The inputs aren't changed."""
    hist, info = {k: list(v) for k, v in hist.items()}, dict(info)
    pool = {aid: Counter(_result(info[aid][1], m) for m in marks) for aid, marks in hist.items()}
    summary = []
    teams = read(path)
    for key in sorted(teams, key=lambda t: (-len(teams[t]), t)):
        team = teams[key]
        new = {aid: Counter(_result(sex, m) for m in marks) for aid, (sex, marks) in team.items()}
        before = sum(map(len, hist.values()))
        same = _pairs(new, pool, MIN_SHARED)
        school = f"app:{key}"
        votes = Counter(info[o][0] for o in same.values()).most_common(1)
        if votes:
            other, n = votes[0]
            smaller = min(len(team), sum(t == other for t, _ in info.values()))
            if n >= SAME_SCHOOL or n >= max(2, SAME_SCHOOL_SHARE * smaller):
                school = other
                taken = set(same.values())
                same |= _pairs({a: r for a, r in new.items() if a not in same},
                               {a: r for a, r in pool.items() if info[a][0] == other and a not in taken}, 1)
        for aid, (sex, marks) in team.items():
            target = same.get(aid, f"app:{aid}")
            hist[target] = _one_copy(hist.get(target, []), marks)
            info.setdefault(target, (school, sex))
            pool[target] = Counter(_result(sex, m) for m in hist[target])
        summary.append(Merged(key, school != f"app:{key}", len(team), len(same),
                              sum(len(m) for _, m in team.values()), sum(map(len, hist.values())) - before))
    return hist, info, summary
