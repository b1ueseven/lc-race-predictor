"""Import one athlete's race history, pasted or from a small text/CSV file.

Made for the quick case: a new athlete arrives (or an athlete has races
the team never logged), and the coach wants the predictor to have their
history now. The coach copies it from wherever it lives (the athlete's
Athletic.net or MileSplit page, a meet results sheet, their own notes)
and pastes it. Nothing is fetched from those sites.

The reader is forgiving about layout. It walks the text line by line and
keeps track of two headings as it goes:

* a season heading, such as "2025 Outdoor", "2024-25 Indoor Season" or
  "2024 Cross Country", which sets the venue and the year for dates that
  leave the year off;
* an event heading, such as "100 Meters", "1600m" or "4x400 Relay Split".

A line with a time on it is a race. Its event is the one named on the
line ("2025-04-05, 400m, 52.31, Meet name") or else the current event
heading. Its date is the one on the line (2025-04-05, 4/5/2025, 4/5,
Apr 5, Apr 5 2025, 5 Apr 2025); a race with no date gets one spread
through its season, in the order given, and is marked as estimated (as a
pasted team season page does).

Nothing is added twice: a race already logged (same event and time, on
the same date or, for a race from a team season page, with an estimated
date in the same season) is left as is, except that an estimated date is
replaced by the real one when the paste has it.

Skipped: field events, relay team times (relay splits are kept), times
marked converted ("c"), DNF/DNS/DQ, and adaptive divisions.
"""

from __future__ import annotations

import calendar
import html
import re
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from racepred.marks import parse_time

from . import athletic
from .events import XC_EVENTS, parse_event, time_problem
from .fix_dates import KeepOrder
from .models import Athlete, Mark, Season
from .race_dates import is_estimated
from .seasons import label, season_for

SOURCE = "athlete_paste"
MAX_CHARS = 200_000
ESTIMATED = "Date estimated: pasted without a date (race order kept, exact date unknown)"

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_abbr) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_name) if m})
_MONTHS["sept"] = 9
_MON = r"(?P<mw>jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\.?"
_DATE_PATTERNS = [
    re.compile(r"\b(?P<y>(?:19|20)\d{2})-(?P<m>\d{1,2})-(?P<d>\d{1,2})\b"),
    re.compile(r"(?<![\d.:])(?P<m>\d{1,2})/(?P<d>\d{1,2})(?:/(?P<y>\d{4}|\d{2}))?(?![\d/])"),
    re.compile(rf"\b{_MON}\s+(?P<d>\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(?P<y>(?:19|20)\d{{2}})\b)?", re.I),
    re.compile(rf"\b(?P<d>\d{{1,2}})\s+{_MON}(?:,?\s+(?P<y>(?:19|20)\d{{2}})\b)?", re.I),
]
# A time: 11.52, 52.3h, 2:05.41, 4:31, 17:02.5. Not signed (wind) and not in brackets.
_TIME = re.compile(r"(?<![\w.:+\-(/])(\d{1,2}:\d{2}(?::\d{2})?(?:\.\d{1,3})?|\d{1,3}\.\d{1,3})([hHc]?)(?![\w.:/)%])")
_SEASON = re.compile(
    r"^(?:(?:fr|so|jr|sr|freshman|sophomore|junior|senior|\d{1,2}(?:th)?\s*grade)\b[\s\-·|,:]*)?"
    r"(?P<y>(?:19|20)\d{2})(?:\s*[-/]\s*(?P<y2>\d{2}|\d{4}))?\s+"
    r"(?P<k>outdoor|indoor|cross\s*country|xc|track)(?:\s+(?:track|track\s*&\s*field|season))*"
    r"|^(?P<k2>outdoor|indoor|cross\s*country|xc)(?:\s+(?:track|season))*\s+(?P<y3>(?:19|20)\d{2})(?:\s*[-/]\s*(?P<y4>\d{2}|\d{4}))?",
    re.I)
_STATUS = re.compile(r"\b(DNF|DNS|DQ|NT|SCR|FS)\b")
_INLINE_EVENT = re.compile(
    r"^(?:\d[\d,.]*\s*(?:m|k|meters?|metres?)?(?:\s*(?:hurdles?|h|steeple(?:chase)?|sc|dash|run|race))?"
    r"|(?:1|one|2|two)?\s*miles?(?:\s*run)?|4\s*x\s*\d+\s*(?:m|meters?)?\s*(?:relay\s*)?split)$", re.I)


@dataclass
class Race:
    line: int
    text: str
    event: str
    relay: bool
    mark: float
    hand: bool
    venue: str
    when: date | None
    meet: str | None
    season_key: tuple[int, str] | None  # (school year, kind) from a season heading
    estimated: bool = False


def _venue_word(text: str) -> str | None:
    low = text.lower()
    if re.search(r"\bindoor\b", low):
        return "indoor"
    if re.search(r"\b(xc|cross\s*country)\b", low):
        return "xc"
    if re.search(r"\boutdoor\b", low):
        return "outdoor"
    return None


_YEAR_HEADING = re.compile(r"^(?P<y>(?:19|20)\d{2})\s+(?P<rest>[A-Za-z][^\t]{1,60})$")
# Summary blocks on an athlete profile that repeat races listed further down (or aren't races).
_SUMMARY = re.compile(r"^(?:rankings|training log|season records|personal records|prs|top marks|progression)(?![a-z])", re.I)


def _sport(line: str) -> str | None:
    """The page's sport, from lines like "Cross Country", "Cross Country Bio", "Track & Field Bio"."""
    low = line.lower().strip()
    if re.fullmatch(r"(?:cross\s*country|xc)(?:\s+bio)?", low):
        return "xc"
    if re.fullmatch(r"(?:track\s*(?:&|and)\s*field|track|outdoor track|indoor track)(?:\s+bio)?", low):
        return "track"
    return None


def _year_heading(line: str) -> int | None:
    """ "2026  Lewis and Clark HS" or "2026  Unattached": a season heading on an Athletic.net
    athlete profile, giving only the year (the sport comes from the page)."""
    m = _YEAR_HEADING.match(line.strip())
    if not m or _TIME.search(line) or _event_heading(m.group("rest")) is not None:
        return None
    return int(m.group("y"))


def _season_heading(line: str) -> tuple[int, str, bool] | None:
    """(heading year, kind, was a range like 2024-25) for a season heading line."""
    if _TIME.search(line):
        return None
    m = _SEASON.match(line.strip())
    if not m:
        return None
    kind_word = (m.group("k") or m.group("k2")).lower()
    kind = "xc" if kind_word.startswith(("cross", "xc")) else "indoor" if kind_word == "indoor" else "outdoor"
    year = int(m.group("y") or m.group("y3"))
    ranged = bool(m.group("y2") or m.group("y4"))
    return year, kind, ranged


def _school_year_of(year: int, kind: str, ranged: bool) -> int:
    """A heading's year -> the school year (Aug 1 start) of that season.

    "2025 Outdoor" is spring 2025 (school year 2024). "2024 Cross Country"
    is fall 2024. "2024-25 Indoor" starts in 2024; "2025 Indoor" alone is
    taken as the winter that ends in 2025.
    """
    if kind == "xc" or (kind == "indoor" and ranged):
        return year
    return year - 1


def _find_date(line: str, season: tuple[int, str] | None, today: date) -> tuple[date | None, tuple[int, int]]:
    """The date on a line and where it sits (start, end), or (None, (0, 0))."""
    for pat in _DATE_PATTERNS:
        for m in pat.finditer(line):
            g = m.groupdict()
            try:
                month = int(g["m"]) if g.get("m") else _month_key(g["mw"])
                day = int(g["d"])
            except (KeyError, ValueError, TypeError):
                continue
            if not (1 <= month <= 12 and 1 <= day <= 31):
                continue
            y = g.get("y")
            if y:
                year = int(y) + (2000 if len(y) == 2 else 0)
            elif season:
                sy, _kind = season
                year = sy if month >= 8 else sy + 1
            else:
                year = today.year if (month, day) <= (today.month, today.day) else today.year - 1
            try:
                return date(year, month, day), m.span()
            except ValueError:
                continue
    return None, (0, 0)


def _month_key(word: str) -> int:
    w = word.lower().rstrip(".")
    if w in _MONTHS:
        return _MONTHS[w]
    return _MONTHS[w[:3]]


def _cells(line: str) -> list[str]:
    return [c.strip() for c in re.split(r"\t|,|;|\s{2,}|\|", line) if c.strip()]


def _inline_event(line: str) -> tuple[str, bool, str] | None:
    """An event named in its own cell of a results line: (code, relay split, cell text)."""
    for cell in _cells(line):
        if len(cell) > 30 or not _INLINE_EVENT.match(cell):
            continue
        if re.fullmatch(r"\d{1,3}(?:\.\d+)?|\d{1,2}:\d{2}.*", cell):
            continue  # a bare number is a time or a place, not an event
        try:
            code, relay = parse_event(cell)
        except ValueError:
            continue
        return code, relay, cell
    for word in line.split():  # "400m 52.31 Apr 5": an event with its unit, between single spaces
        if re.fullmatch(r"\d{2,5}(?:m|mh|k|sc)|mile", word, re.I):
            try:
                code, relay = parse_event(word)
            except ValueError:
                continue
            return code, relay, word
    return None


def _event_heading(line: str):
    """athletic.Section for an event heading line, or None when the line isn't one."""
    if _TIME.search(line) or len(line) > 60:
        return None
    sec = athletic._classify_header(line)
    if sec.event or sec.skip_reason in ("field event", "relay team", "adaptive division"):
        return sec
    return None


def _meet(line: str, spans: list[tuple[int, int]]) -> str | None:
    """What's left of a line once the date, time, event and place are taken out: usually the meet."""
    chars = list(line)
    for a, b in spans:
        for i in range(a, b):
            chars[i] = " "
    rest = "".join(chars)
    cells = []
    for c in _cells(rest):
        c = c.strip(" -–·|")
        if not c or re.fullmatch(r"(?:\d{1,3}(?:st|nd|rd|th)?|[+\-]?\d+(?:\.\d+)?|\(?[+\-]?\d\.\d\)?|PR|SR|SB|PB|h|FAT|"
                                  r"(?:fr|so|jr|sr)\.?|(?:heat|flight|section)\s*\d+|[FfPpSs]\d*|w)", c, re.I):
            continue
        cells.append(c)
    text = " ".join(cells).strip()
    return text[:200] or None


# Division and round cell at the end of a club/USATF result row: "17-18 F", "Club F", "EE P", "1 P".
# Kept with the meet name, with the round letter spelled out: "Meet · 17-18 Final".
_DIVISION = re.compile(r"\t\s*(?P<div>[\w-]{1,8})?\s+(?P<round>[PFSQ])\s*$")
_ROUNDS = {"P": "Prelim", "F": "Final", "S": "Semifinal", "Q": "Quarterfinal"}


def _division(m: re.Match) -> str:
    return " · " + " ".join(x for x in (m["div"], _ROUNDS[m["round"]]) if x)
_TIME_ONLY = re.compile(r"^\s*\d{1,2}(?::\d{2}){0,2}\.\d{1,3}[hH]?(?:\s*\([+-]?\d{1,2}(?:\.\d)?\))?\s*$")  # "10.99 (1.4)"


def _join_split_rows(lines: list[str]) -> list[tuple[int, str]]:
    """Athlete pages on Athletic.net show a result over two lines: the time alone, then "Jun 27, 2026<TAB>Meet".
    Put such pairs back on one line (numbered by the time's line) so the date and meet stay with the time."""
    out: list[tuple[int, str]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if _TIME_ONLY.match(line):
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                nxt = _DIVISION.sub(_division, athletic.strip_flags(lines[j].strip()))
                if _TIME.search(nxt) is None and _find_date(nxt, None, date.max)[0] is not None:
                    out.append((i + 1, f"{line.strip()}\t{nxt}"))
                    i = j + 1
                    continue
        out.append((i + 1, line))
        i += 1
    return out


def parse(text: str, today: date) -> tuple[list[Race], list[str]]:
    if len(text) > MAX_CHARS:
        raise ValueError("That paste is too long; paste one athlete's results at a time.")
    races: list[Race] = []
    warnings: list[str] = []
    # (school year, kind); kind is None when a heading gave only a year on a track page.
    season: tuple[int, str | None] | None = None
    section = None  # athletic.Section for the current event heading
    sport: str | None = None  # "xc" or "track", when the page says
    in_summary = False  # inside a Rankings / Training Log / Season Records block
    text = html.unescape(text)
    for n, raw in _join_split_rows(text.replace("\r", "\n").split("\n")):
        line = athletic.strip_flags(raw.strip())
        if not line:
            continue
        sport = _sport(line) or sport
        if _SUMMARY.match(line):
            in_summary, section = True, None
            continue
        head = _season_heading(line)
        if head:
            y, kind, ranged = head
            season, section, in_summary = (_school_year_of(y, kind, ranged), kind), None, False
            continue
        year = _year_heading(line)
        if year is not None:
            # Cross country: fall of that year. Track: the winter and spring that end in that year.
            season = (year, "xc") if sport == "xc" else (year - 1, None)
            section, in_summary = None, False
            continue
        if in_summary:
            continue
        sec = _event_heading(line)
        if sec is not None:
            section = sec
            continue
        if _TIME.search(line) is None or _STATUS.search(line):
            continue
        inline = _inline_event(line)
        if inline:
            event, relay, cell = inline
            ev_span = (line.find(cell), line.find(cell) + len(cell))
        elif section is not None and section.event and not section.skip_reason:
            event, relay, ev_span = section.event, section.relay, (0, 0)
        else:
            if section is None:
                warnings.append(f"Line {n}: no event found for {line[:60]!r}, skipped.")
            continue  # under a field event / relay team heading, or no event: skip quietly
        when, d_span = _find_date(line, season, today)
        # Times inside the date (e.g. "4/5") can't be confused: the date pattern needs "/" or a month name.
        times = [m for m in _TIME.finditer(line) if not (d_span[0] <= m.start() < d_span[1])]
        if not times:
            continue
        tm = times[0]
        if tm.group(2).lower() == "c":
            continue  # converted mark: not a real race in this event
        try:
            value = parse_time(tm.group(1))
        except ValueError:
            warnings.append(f"Line {n}: couldn't read the time {tm.group(1)!r}.")
            continue
        if value is None:
            continue
        problem = time_problem(event, value, relay)
        if problem:
            warnings.append(f"Line {n}: skipped {tm.group(1)!r}. {problem}")
            continue
        venue = (_venue_word(line) or (season[1] if season else None)
                 or ("xc" if sport == "xc" and event in XC_EVENTS else None)
                 or ("xc" if event in XC_EVENTS and when and 8 <= when.month <= 11 else None)
                 or ("indoor" if when and when.month in (12, 1, 2) else "outdoor"))
        if venue == "xc" and event not in XC_EVENTS:
            venue = "outdoor"
        if when is None and _meet(line, [tm.span(), ev_span]):
            continue  # undated and wordy: page clutter (videos, links), not a race line
        if when is None and (season is None or season[1] is None):
            warnings.append(f"Line {n}: no date and no season heading above it, skipped ({line[:60]!r}).")
            continue
        if when is not None and when > today:
            warnings.append(f"Line {n}: date {when.isoformat()} is in the future, skipped.")
            continue
        races.append(Race(line=n, text=line[:120], event=event, relay=relay, mark=value,
                          hand=tm.group(2).lower() == "h", venue=venue, when=when,
                          meet=_meet(line, [d_span, tm.span(), ev_span]), season_key=season))
    _fill_dates(races, today, warnings)
    return races, warnings


def _fill_dates(races: list[Race], today: date, warnings: list[str]) -> None:
    """Undated races get dates spread through their season's meet weeks, in the order given."""
    groups: dict[tuple, list[Race]] = {}
    for r in races:
        if r.when is None and r.season_key:
            groups.setdefault((r.season_key, r.event, r.relay), []).append(r)
    for ((year, kind), _event, _relay), rs in groups.items():
        try:
            start, end = athletic.meet_window(year, kind, today)
        except ValueError:
            for r in rs:
                warnings.append(f"Line {r.line}: its season hasn't started yet, skipped.")
                races.remove(r)
            continue
        for r, d in zip(rs, athletic.spread_dates(len(rs), start, end)):
            r.when, r.estimated = d, True


# ---- preview and save --------------------------------------------------------

def _season_of(db: Session, team_id: int, r: Race) -> Season:
    return season_for(db, team_id, r.when, r.venue)


def plan(db: Session, athlete: Athlete, text: str, today: date) -> dict:
    """Read the paste and compare it with what's already logged. Saves nothing except new season rows."""
    races, warnings = parse(text, today)
    existing = db.scalars(select(Mark).where(Mark.athlete_id == athlete.id)).all()
    used: set[int] = set()
    rows = []
    for r in races:
        season = _season_of(db, athlete.team_id, r)
        kind = "relay_split" if r.relay else "race"
        same = [m for m in existing if m.id not in used and m.event == r.event and m.kind == kind
                and abs(m.mark - r.mark) < 0.005]
        # An estimate that happens to be on the right day is still an estimate until now.
        exact = next((m for m in same if m.date == r.when and (r.estimated or not is_estimated(m.notes))), None)
        loose = next((m for m in same if m.season_id == season.id and
                      (m.source == athletic.SOURCE or is_estimated(m.notes))), None)
        if exact is None and r.estimated:
            exact = next((m for m in same if m.season_id == season.id), None)
        status, match = "new", None
        if exact is not None:
            status, match = "already", exact
        elif loose is not None:
            status, match = "adds_date", loose
        if match is not None:
            used.add(match.id)
        rows.append({"line": r.line, "text": r.text, "date": r.when.isoformat(), "estimated": r.estimated,
                     "event": r.event, "relay": r.relay, "mark": r.mark, "hand_timed": r.hand, "venue": r.venue,
                     "meet": r.meet, "season": label(season), "status": status,
                     "_race": r, "_season_id": season.id, "_match": match})
    return {
        "races": rows,
        "new": sum(1 for x in rows if x["status"] == "new"),
        "adds_date": sum(1 for x in rows if x["status"] == "adds_date"),
        "already": sum(1 for x in rows if x["status"] == "already"),
        "warnings": warnings[:100],
    }


def public(p: dict) -> dict:
    return {**p, "races": [{k: v for k, v in r.items() if not k.startswith("_")} for r in p["races"]]}


def save(db: Session, athlete: Athlete, coach_id: int, text: str, today: date, skip_lines: set[int]) -> dict:
    p = plan(db, athlete, text, today)
    created = dated = already = skipped = 0
    order = KeepOrder(db, [r["_match"] for r in p["races"]
                           if r["status"] == "adds_date" and r["_race"].line not in skip_lines], today)
    for row in p["races"]:
        r: Race = row["_race"]
        if r.line in skip_lines:
            skipped += 1
            continue
        if row["status"] == "already":
            already += 1
            continue
        if row["status"] == "adds_date":
            m: Mark = row["_match"]
            m.date, m.season_id, m.notes = r.when, row["_season_id"], None
            m.meet = m.meet or r.meet
            m.source = SOURCE  # a re-pasted team season page now counts it as already entered
            dated += 1
            continue
        db.add(Mark(athlete_id=athlete.id, season_id=row["_season_id"], date=r.when, event=r.event, mark=r.mark,
                    kind="relay_split" if r.relay else "race", venue=r.venue, hand_timed=r.hand,
                    meet=r.meet, notes=ESTIMATED if r.estimated else None, source=SOURCE, entered_by=coach_id))
        created += 1
    order.after()
    db.flush()
    return {"created": created, "dates_added": dated, "already_entered": already, "skipped": skipped}
