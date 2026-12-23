"""Import a team's season results pasted from Athletic.net.

Coaches copy their team's season page (one sex, one season) and paste it.
Nothing is fetched from Athletic.net: the coach copies their own page by
hand, which keeps us inside its terms (no scraping or automated
collection).

The pasted page looks like this, one block per event:

    100 Meters
    Age  Gr  Athlete         PB     SB
    17   10  Jordan Example  11.16  11.22
    11.32
    11.22
    12   Sam Example         12.04  12.04
    12.04
    400 Meters Relay Split
    ...
    47.9h

The marks under each athlete are that athlete's races in that event this
season, oldest first. The page has no dates or meet names, so each mark
gets an estimated date: an athlete's marks in an event are spread evenly
across the season in the order given. Order inside one event is right;
how events line up against each other (which 200 came before which 400)
is not known.

Re-pasting the same season replaces the marks an earlier paste of that
season saved (per athlete and event), so pasting again later in the season
never double counts. A pasted mark that matches a result already entered
another way (same athlete, season, event and time) is not added again.

Field events, full relays and adaptive divisions (Unified, Ambulatory,
wheelchair) are skipped.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from datetime import date, timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from racepred.ingest import athletic_xc as axc
from racepred.marks import parse_time

from .events import XC_EVENTS, parse_event, time_problem
from .models import Athlete, Mark, Season
from .seasons import KIND_NAMES, label, season_bounds, school_year

SOURCE = "athletic_season"
MAX_CHARS = 1_000_000
SKIP_DIVISIONS = ("unified", "ambulatory", "wheelchair", "seated", "para ")
FIELD_WORDS = ("shot", "discus", "javelin", "hammer", "jump", "vault", "throw", "weight",
               "pentathlon", "heptathlon", "decathlon", "walk")
# Weeks when meets are actually held, per season kind (month, day): marks are spread over these.
MEET_WINDOW = {"outdoor": ((3, 15), (5, 31)), "indoor": ((12, 10), (2, 28)), "xc": ((9, 1), (11, 10))}
NOTE = "Date estimated: pasted from an Athletic.net season page (race order kept, exact date unknown)"

_MARK = re.compile(r"^\d{1,2}(?::\d{2}){0,2}(?:\.\d{1,3})?\s*[hH]?$")
_FIELDISH = re.compile(r"^\d[\d:.\-'\"\s]*m?$")
_TOKEN = re.compile(r"^(?:\d[\d:.\-'\"]*[hHwWm]?|NT|NH|ND|NM|--|—)$")
_HEADER = re.compile(r"^(?:\d[\d,.]*\s*(?:meters?|metres?|m|k|miles?)\b|mile\b|two mile\b|\d\s*x\s*\d+)", re.I)


@dataclass
class PastedAthlete:
    name: str
    grade: int | None
    marks: list[tuple[float, bool]] = field(default_factory=list)  # (seconds, hand timed)
    dates: list[date] = field(default_factory=list)  # real race dates, when the page has them
    sex: str | None = None  # from the page's Mens/Womens block; None = the Boys/Girls choice


@dataclass
class Section:
    header: str
    event: str | None = None
    relay: bool = False
    skip_reason: str | None = None
    athletes: list[PastedAthlete] = field(default_factory=list)


@dataclass
class ParsedPage:
    sections: list[Section]
    warnings: list[str]
    dated: bool = False  # marks carry real dates (Season Bests or Results Grid page)

    @property
    def used(self) -> list[Section]:
        return [s for s in self.sections if s.event and not s.skip_reason]


def _mark(text: str) -> tuple[float, bool] | None:
    s = text.strip()
    hand = s[-1:] in ("h", "H")
    value = parse_time(s.rstrip("hH").strip())
    return (value, hand) if value is not None else None


def _classify_header(line: str) -> Section:
    sec = Section(header=line)
    low = line.lower()
    if any(w in low for w in SKIP_DIVISIONS) or low.endswith(" para"):
        sec.skip_reason = "adaptive division"
    elif any(w in low for w in FIELD_WORDS):
        sec.skip_reason = "field event"
    elif "relay" in low and "split" not in low:
        sec.skip_reason = "relay team"
    elif not _HEADER.match(line.strip()):
        sec.skip_reason = "not a running event"
    else:
        try:
            sec.event, sec.relay = parse_event(line)
        except ValueError:
            sec.skip_reason = "not a running event"
    return sec


def _athlete_line(line: str) -> PastedAthlete | None:
    """ "[age] [grade] Name PB SB" -> PastedAthlete, or None when the line isn't one."""
    tokens = line.split()
    if len(tokens) < 3 or not (_TOKEN.match(tokens[-1]) and _TOKEN.match(tokens[-2])):
        return None
    body = tokens[:-2]
    nums = []
    while body and body[0].isdigit() and len(nums) < 2:
        nums.append(int(body.pop(0)))
    if not body or not any(ch.isalpha() for ch in " ".join(body)):
        return None
    grade = nums[-1] if nums and nums[-1] <= 12 else None
    return PastedAthlete(name=" ".join(body), grade=grade)


# Markers Athletic.net puts after a mark: "15:09.8PB", "15:59.6 SB", "11.52 PR *". The mark still counts.
_FLAGS = re.compile(r"(?<=[\d.hH])[ ]?(?:PB|SB|PR|SR)\b\*?|(?<=[\d.hH])[ ]?\*", re.I)


def strip_flags(line: str) -> str:
    return _FLAGS.sub("", _FLAGS.sub("", line)).strip()


def parse_page(text: str) -> ParsedPage:
    sections: list[Section] = []
    warnings: list[str] = []
    current: Section | None = None
    athlete: PastedAthlete | None = None
    for raw in text.replace("\r", "\n").split("\n"):
        line = strip_flags(raw.strip())
        if not line:
            continue
        low = line.lower()
        if ("athlete" in low or "team members" in low) and ("pb" in low.split() or "sb" in low.split()):
            continue  # column headings
        if _MARK.match(line) or _FIELDISH.match(line) or line.upper() in ("DNF", "DNS", "DQ", "NT", "SCR", "FS"):
            if current is None or current.skip_reason or athlete is None:
                continue
            try:
                m = _mark(line)
            except ValueError:
                warnings.append(f"{current.header}: couldn't read the mark {line!r} for {athlete.name}")
                continue
            problem = time_problem(current.event, m[0], current.relay) if m else None
            if problem:
                warnings.append(f"{current.header}: skipped {line!r} for {athlete.name}. {problem}")
            elif m is not None:
                athlete.marks.append(m)
            continue
        found = _athlete_line(line)
        if found is not None:
            athlete = None
            if current is not None and not current.skip_reason:
                athlete = found
                current.athletes.append(found)
            continue
        current, athlete = _classify_header(line), None
        sections.append(current)
    if not any(s.event and not s.skip_reason for s in sections):
        warnings.append("No running events found. Copy the whole season page, starting at an event name such as \"100 Meters\".")
    return ParsedPage(sections, warnings)


# ---- pages with real dates: Season Bests and cross country Results Grid ------------

def _bests_year(kind: str, year: int) -> int:
    """The year Athletic.net puts on a season's Season Bests page (XC: fall; track: spring)."""
    return year if kind == "xc" else year + 1


def _event_for(code: str, kind: str) -> tuple[str | None, str | None]:
    """(event code the app stores, reason it's skipped)."""
    if kind == "xc":
        return (code, None) if code in XC_EVENTS else (None, "cross country distance the app doesn't use yet")
    try:
        ev, relay = parse_event(code)
    except ValueError:
        return None, "not a running event"
    return (ev, None) if not relay else (None, "relay team")


def parse_dated(text: str, kind: str, year: int, sex: str) -> ParsedPage | None:
    """A Season Bests or Results Grid paste as a ParsedPage with real dates, or None for other pages."""
    if axc.is_grid(text):
        pages, what = axc.parse_grid_file(text, "", sex), "Results Grid"
    elif axc.looks_like_bests(text):
        pages, what = axc.parse_bests_file(text, "", default_year=_bests_year(kind, year)), "Season Bests"
    else:
        return None
    warnings = sorted({w for pg in pages for w in pg.warnings})
    want = _bests_year(kind, year)
    # A Season Bests page holds boys and girls together: import both, each runner's sex from its block.
    # A Results Grid page is one sex, the Boys/Girls choice.
    both = what == "Season Bests"
    chosen = []
    for s_ in (("M", "F") if both else (sex,)):
        mine = [pg for pg in pages if pg.sex == s_]
        page = next((pg for pg in mine if pg.year == want), None)
        if page is None and mine:
            page = max(mine, key=lambda pg: pg.year)
            warnings.insert(0, f"The page has no {want} results, so its {page.year} results are shown.")
        if page is not None:
            chosen.append(page)
    sections: dict[str, Section] = {}
    for page in chosen:
        for r in page.runners:
            for col, sec, code in sorted(r.cells, key=lambda c: page.meets[c[0]][0]):
                section = sections.get(code)
                if section is None:
                    ev, reason = _event_for(code, kind)
                    section = sections[code] = Section(header=f"{code} ({what})", event=ev, skip_reason=reason)
                if section.skip_reason:
                    continue
                psex = page.sex if both else None
                pa = next((a for a in section.athletes if a.name == r.name and a.sex == psex), None)
                if pa is None:
                    pa = PastedAthlete(r.name, r.grade, sex=psex)
                    section.athletes.append(pa)
                d = page.meets[col][0]
                if kind == "indoor" and d.month >= 8:
                    d = d.replace(year=d.year - 1)  # December meets of the winter season
                pa.marks.append((sec, False))
                pa.dates.append(d)
    out = ParsedPage(list(sections.values()), warnings, dated=True)
    if not out.used and not warnings:
        out.warnings.append(f"No races found on this {what} page.")
    return out


# ---- names -----------------------------------------------------------------

_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
_NICKNAMES = [
    {"alex", "alexander", "alexandra", "alexis"}, {"andy", "andrew", "drew"}, {"ben", "benjamin", "benji"},
    {"chris", "christopher", "christian"}, {"dan", "danny", "daniel"}, {"dave", "david"}, {"eli", "elijah"},
    {"gabe", "gabriel"}, {"jake", "jacob"}, {"joe", "joey", "joseph"}, {"jon", "jonathan", "johnny"},
    {"josh", "joshua"}, {"matt", "matthew"}, {"mike", "michael"}, {"nate", "nathan", "nathaniel"},
    {"nick", "nicholas", "nicolas"}, {"sam", "samuel", "samantha"}, {"tom", "tommy", "thomas"},
    {"tony", "anthony"}, {"will", "william", "liam"}, {"zach", "zack", "zachary"}, {"abby", "abigail"},
    {"kate", "katie", "katherine", "kathryn", "kat"}, {"liz", "elizabeth", "beth", "lizzie"},
    {"maddie", "madison", "madeline"}, {"ellie", "eleanor", "elena"}, {"jess", "jessica"},
    {"ty", "tyler"}, {"max", "maxwell", "maximilian"}, {"rob", "robert", "bob", "bobby"},
    {"jim", "james", "jimmy"}, {"ed", "edward", "eddie"}, {"steve", "steven", "stephen"},
    {"tim", "timothy"}, {"greg", "gregory"}, {"charlie", "charles"}, {"jen", "jennifer", "jenny"},
]


def _tokens(name: str) -> list[str]:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z\s\-']", " ", s).replace("'", "")
    toks = [t for t in re.split(r"[\s\-]+", s) if t]
    while len(toks) > 2 and toks[-1] in _SUFFIXES:
        toks.pop()
    return toks


def _same_first(a: str, b: str) -> bool:
    return a == b or any(a in g and b in g for g in _NICKNAMES)


class NameMatcher:
    """Match pasted names to roster athletes, strictest rule first.

    1. Same words (ignoring case, accents, punctuation and Jr/III).
    2. Same letters with spaces and hyphens removed ("De Guzman" = "DeGuzman").
    3. Same first name and same last word, ignoring middle names or
       nicknames in the middle ("Dylan DK Kendrick" = "Dylan Kendrick").
    4. As 3, with a common nickname for the first name ("Matt" = "Matthew").

    A rule that finds more than one athlete makes the name ambiguous, and the
    coach chooses.
    """

    def __init__(self, athletes: list[Athlete]):
        self.athletes = [(a, _tokens(a.name)) for a in athletes]

    def match(self, name: str) -> tuple[Athlete | None, list[Athlete]]:
        """(athlete, []) when one is found; (None, candidates) when ambiguous; (None, []) when none."""
        p = _tokens(name)
        if not p:
            return None, []
        rules = [
            lambda r: r == p,
            lambda r: "".join(r) == "".join(p),
            lambda r: len(r) >= 2 and len(p) >= 2 and r[0] == p[0] and
            (r[-1] == p[-1] or "".join(r[1:]).endswith(p[-1]) and "".join(p[1:]).endswith(r[-1])),
            lambda r: len(r) >= 2 and len(p) >= 2 and _same_first(r[0], p[0]) and r[-1] == p[-1],
        ]
        for rule in rules:
            found = [a for a, r in self.athletes if r and rule(r)]
            if len(found) == 1:
                return found[0], []
            if len(found) > 1:
                return None, found
        return None, []

    def likely(self, name: str, limit: int = 3) -> list[Athlete]:
        """Close but not certain matches (a typo, a dropped letter, first initial and last name), best first.

        These are only suggestions: the coach confirms them before anything is saved.
        """
        p = _tokens(name)
        if not p:
            return []
        scored = []
        for a, r in self.athletes:
            if not r:
                continue
            score = SequenceMatcher(None, " ".join(p), " ".join(r)).ratio()
            if len(p) >= 2 and len(r) >= 2:
                last = SequenceMatcher(None, p[-1], r[-1]).ratio()
                if r[-1] == p[-1] and r[0][0] == p[0][0]:
                    score = max(score, 0.9)  # same last name, same first initial
                elif _same_first(r[0], p[0]) and last >= 0.8:
                    score = max(score, 0.85)  # same first name, last name off by a letter or two
            if score >= 0.82:
                scored.append((score, a))
        scored.sort(key=lambda t: -t[0])
        return [a for _, a in scored[:limit]]


# ---- seasons and dates -------------------------------------------------------

_TITLE = re.compile(r"\b((?:19|20)\d\d)\s+(outdoor|indoor|cross country|xc)?\s*event progress", re.I)


def looks_like_season_page(text: str) -> bool:
    """True for a pasted or saved Athletic.net season page (rather than a spreadsheet)."""
    head = text[:5000].lower()
    return (bool(_TITLE.search(head)) or bool(re.search(r"age\s+gr\s+athlete\s+pb\s+sb", head))
            or axc.is_grid(text[:20000]) or axc.looks_like_bests(text[:20000]))


def detect_season(text: str) -> tuple[str, int] | None:
    """The season named in the page title, as (kind, school year it starts in).

    Athletic.net names track seasons by their spring year ("2026 Outdoor" is
    spring 2026, "2026 Indoor" winter 2025-26) and cross country by its fall year.
    """
    m = _TITLE.search(text[:5000])
    if not m:
        # Cross country Results Grid ("2026 Results Grid") and Season Bests pages are named by the fall.
        g = next((m for m in map(axc._GRID_HEADER.match, text[:20000].splitlines()) if m), None)
        b = re.search(r"\b((?:19|20)\d\d)\s+season bests", text[:5000], re.I)
        if g:
            return "xc", int(g.group(1))
        if b and _xc_distances_only(text):
            return "xc", int(b.group(1))
        return None
    y = int(m.group(1))
    word = (m.group(2) or "outdoor").lower()
    kind = "xc" if word in ("xc", "cross country") else word
    return kind, (y if kind == "xc" else y - 1)

def _xc_distances_only(text: str) -> bool:
    """True when every distance heading on a Season Bests page is a cross country distance."""
    codes = [axc.distance_code(m.group(1).replace(",", ""), m.group(2))
             for m in (axc._BESTS_DISTANCE.match(l) for l in text.splitlines()) if m]
    return bool(codes) and all(c.endswith("mile") and c != "mile" or c.endswith("m") and int(c[:-1]) >= 3000
                               for c in codes)


def season_choices(today: date) -> list[dict]:
    """Recent seasons, newest first; the first one that has started is the default."""
    out = []
    y = school_year(today)
    for year in range(y, y - 4, -1):
        for kind in ("outdoor", "indoor", "xc"):
            name, start, _ = season_bounds(year, kind)
            if start <= today:
                out.append({"kind": kind, "year": year, "name": name})
    if out:
        out[0]["default"] = True
    return out


def meet_window(year: int, kind: str, today: date) -> tuple[date, date]:
    (sm, sd), (em, ed) = MEET_WINDOW[kind]
    start = date(year if sm >= 8 else year + 1, sm, sd)
    end = date(year if em >= 8 else year + 1, em, ed) if kind != "indoor" else _feb_end(year + 1, ed)
    end = min(end, today)
    if end < start:
        raise ValueError(f"The {label(season_bounds(year, kind)[0])} season hasn't started yet.")
    return start, end


def _feb_end(y: int, d: int) -> date:
    try:
        return date(y, 2, d)
    except ValueError:
        return date(y, 2, 28)


def spread_dates(n: int, start: date, end: date) -> list[date]:
    """n dates in order, evenly through [start, end]: the k-th of n races sits k/(n+1) of the way."""
    span = (end - start).days
    return [start + timedelta(days=round(span * (k + 1) / (n + 1))) for k in range(n)]


# ---- preview and save --------------------------------------------------------

def graduated(grad_year: int | None, today: date) -> bool:
    """True once the athlete's class has finished high school (school years end Jul 31)."""
    return grad_year is not None and grad_year <= school_year(today)


def _grad_year(grade: int | None, year: int) -> int | None:
    return year + 1 + (12 - grade) if grade and 6 <= grade <= 12 else None


def plan(db: Session, team_id: int, text: str, kind: str, year: int, sex: str, today: date) -> dict:
    """Parse and match without saving anything."""
    if len(text) > MAX_CHARS:
        raise ValueError("That paste is too long; paste one season page at a time.")
    if kind not in KIND_NAMES:
        raise ValueError("Season must be outdoor, indoor or xc.")
    if sex not in ("M", "F"):
        raise ValueError("Choose boys or girls.")
    start, end = meet_window(year, kind, today)
    page = parse_dated(text, kind, year, sex) or parse_page(text)
    everyone = list(db.scalars(select(Athlete).where(Athlete.team_id == team_id)).all())
    same_sex = {x: NameMatcher([a for a in everyone if a.sex == x]) for x in ("M", "F")}
    other_sex_of = {x: NameMatcher([a for a in everyone if a.sex != x]) for x in ("M", "F")}
    any_sex = NameMatcher(everyone)
    people: dict[str, dict] = {}
    for sec in page.used:
        for pa in sec.athletes:
            p = people.get(pa.name)
            if p is None:
                psex = pa.sex or sex
                matcher, others = same_sex[psex], other_sex_of[psex]
                a, candidates = matcher.match(pa.name)
                other_sex = False
                if a is None and not candidates:
                    # On the roster but under the other sex (a roster typo is likelier than a new athlete).
                    a, candidates = others.match(pa.name)
                    other_sex = a is not None
                status = "matched" if a else "ambiguous" if candidates else "new"
                if status == "new":
                    candidates = any_sex.likely(pa.name)
                    status = "likely" if candidates else "new"
                p = people[pa.name] = {
                    "name": pa.name, "sex": psex, "grade": pa.grade, "grad_year": _grad_year(pa.grade, year),
                    "status": status, "other_sex": other_sex,
                    "athlete_id": a.id if a else None, "athlete_name": a.name if a else None,
                    "candidates": [{"id": c.id, "name": c.name} for c in candidates],
                    "events": [], "marks": 0}
            p["events"].append(_label(sec))
            p["marks"] += len(pa.marks)
            if p["grade"] is None and pa.grade:
                p["grade"], p["grad_year"] = pa.grade, _grad_year(pa.grade, year)
    warnings = list(page.warnings)
    page_season = detect_season(text)
    if page_season and page_season != (kind, year):
        warnings.insert(0, f"The page says {label(season_bounds(page_season[1], page_season[0])[0])}, "
                           f"but {label(season_bounds(year, kind)[0])} is chosen.")
    for p in people.values():
        p["graduated"] = graduated(p["grad_year"], today)
    counts = {k: sum(1 for p in people.values() if p["status"] == k) for k in ("matched", "likely", "ambiguous", "new")}
    counts["graduated_new"] = sum(1 for p in people.values() if p["status"] == "new" and p["graduated"])
    return {
        "season": label(season_bounds(year, kind)[0]),
        "page_season": ({"kind": page_season[0], "year": page_season[1],
                         "name": season_bounds(page_season[1], page_season[0])[0]} if page_season else None),
        "counts": counts,
        "date_range": [start.isoformat(), end.isoformat()],
        "dated": page.dated,
        "events": [{"header": s.header, "event": _label(s), "athletes": len(s.athletes),
                    "marks": sum(len(a.marks) for a in s.athletes)} for s in page.used],
        # Lines that aren't events at all (page titles, relay team members) aren't worth listing.
        "skipped": [{"header": s.header, "reason": s.skip_reason} for s in page.sections
                    if s.skip_reason and s.skip_reason != "not a running event"],
        "athletes": sorted(people.values(), key=lambda p: (p["status"] == "matched", p["name"])),
        "mark_count": sum(len(a.marks) for s in page.used for a in s.athletes),
        "warnings": warnings[:100],
        "_page": page, "_window": (start, end),
    }


def _label(sec: Section) -> str:
    return f"{sec.event} relay split" if sec.relay else str(sec.event)


def save(db: Session, team_id: int, coach_id: int, text: str, kind: str, year: int, sex: str,
         choices: dict[str, object], today: date) -> dict:
    """Save a paste. choices maps a pasted name to an athlete id, "new" (add to roster) or "skip".

    Matched names need no choice. Unmatched names default to "new", except athletes whose class has
    already graduated (from an earlier season's page), who default to "skip": they won't be back.
    Choosing "new" for one adds them as inactive. Ambiguous and likely names must be chosen.
    """
    p = plan(db, team_id, text, kind, year, sex, today)
    page: ParsedPage = p["_page"]
    start, end = p["_window"]
    name, s_start, s_end = season_bounds(year, kind)
    season = db.scalar(select(Season).where(Season.team_id == team_id, Season.name == name))
    if season is None:
        season = Season(team_id=team_id, name=name, kind=kind, start_date=s_start, end_date=s_end)
        db.add(season)
        db.flush()

    team_ids = set(db.scalars(select(Athlete.id).where(Athlete.team_id == team_id)).all())
    resolved: dict[str, Athlete | None] = {}
    added = 0
    unresolved = []
    for person in p["athletes"]:
        choice = choices.get(person["name"])
        if choice in (None, "") and person["status"] == "matched":
            choice = person["athlete_id"]
        elif choice in (None, "") and person["status"] == "new":
            choice = "skip" if person["graduated"] else "new"
        if choice == "skip":
            resolved[person["name"]] = None
        elif choice == "new":
            first, _, last = person["name"].partition(" ")
            a = Athlete(team_id=team_id, first_name=first, last_name=last, sex=person["sex"],
                        grad_year=person["grad_year"], active=not person["graduated"])
            db.add(a)
            db.flush()
            resolved[person["name"]] = a
            added += 1
        else:
            try:
                aid = int(choice)  # type: ignore[arg-type]
            except (TypeError, ValueError):
                unresolved.append(person["name"])
                continue
            if aid not in team_ids:
                raise ValueError(f"Athlete {aid} isn't on your roster.")
            resolved[person["name"]] = db.get(Athlete, aid)
    if unresolved:
        raise ValueError("Choose who these are: " + ", ".join(unresolved) + ".")

    created = replaced = already = 0
    touched: set[int] = set()
    for sec in page.used:
        mkind = "relay_split" if sec.relay else "race"
        for pa in sec.athletes:
            a = resolved.get(pa.name)
            if a is None or not pa.marks:
                continue
            gone = db.execute(delete(Mark).where(
                Mark.athlete_id == a.id, Mark.season_id == season.id, Mark.event == sec.event,
                Mark.kind == mkind, Mark.source == SOURCE))
            replaced += gone.rowcount or 0
            # Results already entered another way (manual, spreadsheet): don't add them twice.
            others = [m.mark for m in db.scalars(select(Mark).where(
                Mark.athlete_id == a.id, Mark.season_id == season.id, Mark.event == sec.event,
                Mark.kind == mkind, Mark.source != SOURCE))]
            dates = pa.dates if len(pa.dates) == len(pa.marks) else spread_dates(len(pa.marks), start, end)
            for (value, hand), d in zip(pa.marks, dates):
                hit = next((i for i, o in enumerate(others) if abs(o - value) < 0.005), None)
                if hit is not None:
                    others.pop(hit)
                    already += 1
                    continue
                db.add(Mark(athlete_id=a.id, season_id=season.id, date=d, event=sec.event, mark=value,
                            kind=mkind, venue=kind, hand_timed=hand,
                            notes="From an Athletic.net Season Bests or Results Grid page" if pa.dates else NOTE,
                            source=SOURCE,
                            entered_by=coach_id))
                created += 1
            touched.add(a.id)
    return {"season": label(name), "created": created, "replaced": replaced, "already_entered": already,
            "athletes_added": added, "skipped_names": sorted(n for n, a in resolved.items() if a is None),
            "athletes_changed": sorted(touched)}
