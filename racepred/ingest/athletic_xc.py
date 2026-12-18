"""Cross country team season pages from Athletic.net ("Results Grid"), copied by hand.

Same rules as the track season pages (racepred.ingest.athletic_season): the
raw text stays in project files, athletes are stored only as a keyed hash of
team + name (so a runner links to their own track seasons), and everything is
tagged as source athletic.net_manual.

The Results Grid shows one row per runner and one column per meet:

    11<TAB>16<TAB>                 grade, age (optional)
    AK                             avatar initials (or a blank line)
    Name<TAB>17:25.5 3<TAB> <TAB>18:01.2 3 ...

Each mark is followed by a distance code from the page's
"Race Distances: 1 2.1 Miles | 2 2.5 Miles | 3 5000 Meters" line (codes differ
by season), and the columns follow the page's "Meet List" in order, which
gives every race a real date. A long row can wrap onto a second line; the cell
at the wrap is then repeated, which is detected by the column count.

The page heading says "20XX Outdoor Results Grid"; 20XX is the fall of the
cross country season.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

_GRID_HEADER = re.compile(r"^\s*(20\d\d)\s+(?:outdoor\s+|cross country\s+|xc\s+)?results grid\s*$", re.IGNORECASE)
_DISTANCES = re.compile(r"^\s*race distances\s*:\s*(.+)$", re.IGNORECASE)
_DIST_ITEM = re.compile(r"(\d+)\s+(\d+(?:\.\d+)?)\s*(miles?|meters?|m|k|km)\b", re.IGNORECASE)
_CELL = re.compile(r"^(\d{1,2}:\d{2}(?:\.\d{1,2})?)\s+(\d{1,2})$")
_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MEET_DAY = re.compile(r"^\s*([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})\s*$")
_GRADE = re.compile(r"^\s*(\d{1,2})\t")


def is_grid(text: str) -> bool:
    return any(_GRID_HEADER.match(l) for l in text.splitlines())


def distance_code(amount: str, unit: str) -> str:
    """'2.5', 'Miles' -> '2.5mile'; '5000', 'Meters' -> '5000m'; '4', 'K' -> '4000m'."""
    x = float(amount)
    u = unit.lower()
    if u.startswith("mile"):
        return {1: "mile", 2: "2mile"}.get(x, f"{amount}mile") if x.is_integer() else f"{amount}mile"
    if u in ("k", "km"):
        x *= 1000
    return f"{int(round(x))}m"


@dataclass
class GridRunner:
    name: str
    grade: int | None
    cells: list[tuple[int, float, str]] = field(default_factory=list)  # (meet column, seconds, event)


@dataclass
class GridPage:
    team: str
    year: int
    sex: str
    meets: list[tuple[dt.date, str]]
    runners: list[GridRunner]
    warnings: list[str]

    @property
    def n_marks(self) -> int:
        return sum(len(r.cells) for r in self.runners)


def _seconds(text: str) -> float:
    m, s = text.split(":")
    return int(m) * 60 + float(s)


def parse_grid_season(lines: list[str], team: str, year: int, sex: str) -> GridPage:
    warnings: list[str] = []
    codes: dict[str, str] = {}
    meets: list[tuple[dt.date, str]] = []
    rows: list[tuple[int | None, list[str]]] = []  # (grade, cells incl. name)
    grade = None
    i = 0
    while i < len(lines):
        line = lines[i].rstrip("\n ")
        dm = _DISTANCES.match(line)
        if dm:
            codes = {c: distance_code(a, u) for c, a, u in _DIST_ITEM.findall(dm.group(1))}
        elif line.strip().lower() == "meet list":
            j = i + 1
            while j + 1 < len(lines):
                day = _MEET_DAY.match(lines[j])
                if not day or day.group(1).lower() not in _MONTHS:
                    break
                meets.append((dt.date(year, _MONTHS[day.group(1).lower()], int(day.group(2))),
                              lines[j + 1].strip()))
                j += 2
            i = j
            continue
        elif _GRADE.match(line) and not re.search(r"[A-Za-z]", line):
            grade = int(_GRADE.match(line).group(1))
        elif "\t" in line:
            cells = line.split("\t")
            if re.search(r"[A-Za-z]", cells[0]) and any(_CELL.match(c.strip()) for c in cells[1:]):
                rows.append((grade if grade and 6 <= grade <= 12 else None, cells))
                grade = None
            elif _CELL.match(cells[0].strip()) and rows:
                rows[-1][1].append("\x00")  # wrap marker
                rows[-1][1].extend(cells)
        i += 1

    runners = []
    for g, cells in rows:
        name, cols = cells[0].strip(), cells[1:]
        if "\x00" in cols:
            k = cols.index("\x00")
            head, tail = cols[:k], cols[k + 1:]
            while head and not head[-1].strip():
                head.pop()
            # The cell at the wrap spills onto the next line: either repeated, or holding a
            # second mark from the same meet. Either way it is one column; keep the first mark.
            if meets and head and tail and len(head) + len(tail) == len(meets) + 1:
                tail = tail[1:]
            cols = head + tail
        r = GridRunner(name, g)
        for col, c in enumerate(cols):
            m = _CELL.match(c.strip())
            if not m:
                continue
            ev = codes.get(m.group(2))
            if ev is None:
                warnings.append(f"distance code {m.group(2)} not in the Race Distances line")
                continue
            r.cells.append((col, _seconds(m.group(1)), ev))
        if r.cells:
            runners.append(r)
    width = max((c for r in runners for c, *_ in r.cells), default=-1) + 1
    if not meets:
        warnings.append("No Meet List found: cross country dates are unknown, season skipped.")
        runners = []
    elif width > len(meets):
        warnings.append(f"Rows have {width} meet columns but the Meet List has {len(meets)} meets; season skipped.")
        runners = []
    if not codes:
        warnings.append("No 'Race Distances' line found.")
    return GridPage(team, year, sex, meets, runners, sorted(set(warnings)))


def parse_grid_file(text: str, team: str, sex: str) -> list[GridPage]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    pages, year, body = [], None, []
    for line in lines + ["2000 Results Grid"]:  # sentinel flushes the last season
        m = _GRID_HEADER.match(line)
        if m:
            if year is not None:
                pages.append(parse_grid_season(body, team, year, sex))
            year, body = int(m.group(1)), []
        else:
            body.append(line)
    return pages


# ---- "Season Bests" page ------------------------------------------------------------
#
# The team's cross country Season Bests page lists boys and girls together: for each
# season ("2026 Season Bests"), each distance ("5,000 Meters  | "), then " Mens" and
# " Womens", one row per runner with their best mark, its date and meet:
#
#     1.<TAB>12<TAB>18<TAB>             rank, grade, age
#     JB                                 avatar initials
#     Name<TAB><TAB>9:50.4 PB<TAB>Sep 12<TAB>Meet name...
#
# One mark per runner per distance per season, which is what the model uses (the best
# cross country race of the most recent fall).

_BESTS_HEADER = re.compile(r"^\s*(20\d\d)\s+season bests\s*$", re.IGNORECASE)
_BESTS_DISTANCE = re.compile(r"^\s*([\d.,]+)\s*(miles?|meters?|k|km)\s*\|?\s*$", re.IGNORECASE)
_BESTS_SEX = re.compile(r"^\s*(mens|womens|boys|girls)\s*$", re.IGNORECASE)
_BESTS_RANK = re.compile(r"^\s*\d+\.(?:\t|\s+)(\d{1,2})?(?:\t|\s+|$)")
_BESTS_ROW = re.compile(r"^([^\t]*[A-Za-z][^\t]*?)(?:\t+|\s{2,})(\d{1,2}:\d{2}(?:\.\d{1,2})?)(?:\s*[A-Z]{1,3})?(?:\t|\s{2,})"
                        r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})(?:\t|\s{2,})(.*)$")


def is_bests(text: str) -> bool:
    return any(_BESTS_HEADER.match(l) for l in text.splitlines())


def looks_like_bests(text: str) -> bool:
    """A Season Bests page, with or without its "2026 Season Bests" title: a distance
    heading followed (within a few lines) by a Mens/Womens block."""
    lines = [l for l in text.replace("\r", "\n").split("\n") if l.strip()]
    for i, line in enumerate(lines):
        if _BESTS_DISTANCE.match(line) and any(_BESTS_SEX.match(l) for l in lines[i + 1:i + 4]):
            return True
    return is_bests(text)


def parse_bests_file(text: str, team: str, default_year: int | None = None) -> list[GridPage]:
    """Both sexes, every season, from a Season Bests page.

    default_year is the year for marks before any "2026 Season Bests" title (a paste that
    starts at the first distance).
    """
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    pages: dict[tuple[int, str], GridPage] = {}
    runners: dict[tuple[int, str, str], GridRunner] = {}
    year, event, sex = default_year, None, None
    grade = None
    for line in lines:
        if m := _BESTS_HEADER.match(line):
            year, event, sex = int(m.group(1)), None, None
        elif year and (m := _BESTS_DISTANCE.match(line)):
            event, sex = distance_code(m.group(1).replace(",", ""), m.group(2)), None
        elif year and event and (m := _BESTS_SEX.match(line)):
            sex = "F" if m.group(1).lower().startswith(("w", "g")) else "M"
        elif year and event and sex and (m := _BESTS_RANK.match(line)):
            grade = int(m.group(1)) if m.group(1) else None
        elif year and event and sex and (m := _BESTS_ROW.match(line)):
            mon = m.group(3).lower()
            if mon not in _MONTHS:
                continue
            page = pages.setdefault((year, sex), GridPage(team, year, sex, [], [], []))
            meet = (dt.date(year, _MONTHS[mon], int(m.group(4))), m.group(5).strip())
            if meet not in page.meets:
                page.meets.append(meet)
            name = m.group(1).strip()
            r = runners.get((year, sex, name))
            if r is None:
                r = runners[(year, sex, name)] = GridRunner(name, grade if grade and 6 <= grade <= 12 else None)
                page.runners.append(r)
            sec = int(m.group(2).split(":")[0]) * 60 + float(m.group(2).split(":")[1])
            r.cells.append((page.meets.index(meet), sec, event))
            grade = None
    return list(pages.values())
