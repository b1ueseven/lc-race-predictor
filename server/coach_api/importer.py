"""Spreadsheet import: rosters, past race results, and the workout log.

Two steps so nothing lands in the database by surprise:

1. preview: read the file (CSV or Excel), list its columns, suggest which
   column is which field, and show the first rows.
2. commit: with the coach's column choices, validate every row, report
   errors by row number, and save the rows that are valid (or nothing, on
   a dry run).

Race results can bring their athletes with them: with a Boys/Girls column, a
name that isn't on the roster is added to it. A race already saved with an
estimated date (race_dates.py) gets the sheet's date instead of a second copy.

The 2027 workout log workbook's Roster, Log and Mileage tabs are
recognised by their column names.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date, datetime, time, timedelta

import openpyxl
from sqlalchemy import select
from sqlalchemy.orm import Session

from racepred.marks import parse_time

from .coach_inputs import today_local
from .athletic import NameMatcher, graduated, looks_like_season_page
from .events import XC_EVENTS, parse_event, time_problem
from .fix_dates import KeepOrder, give_date
from .models import Athlete, Mark, Mileage, Workout
from .race_dates import PREFIX
from .schemas import _sex
from .seasons import school_year, season_for

MAX_ROWS = 20000

FIELDS = {
    "roster": {
        "code": ["athlete id", "id", "athlete code", "student id"],
        "full_name": ["name", "name (coaches only)", "athlete", "athlete name", "full name"],
        "first_name": ["first name", "first", "firstname", "given name"],
        "last_name": ["last name", "last", "lastname", "surname", "family name"],
        "sex": ["gender", "sex", "boys/girls", "m/f", "division"],
        "grad_year": ["grad year", "graduation year", "class", "grad", "year of graduation"],
        "event_group": ["event group", "group", "events", "event area"],
        "active": ["active?", "active", "status"],
    },
    "results": {
        "code": ["athlete id", "id", "athlete code"],
        "full_name": ["name", "athlete", "athlete name", "full name"],
        "first_name": ["first name", "first"],
        "last_name": ["last name", "last"],
        "sex": ["boys/girls", "boys / girls", "gender", "sex", "m/f"],
        "grad_year": ["grad year", "graduation year", "class of", "class", "grad"],
        "date": ["date", "meet date", "race date"],
        "event": ["event", "event name", "race"],
        "mark": ["mark", "time", "result", "performance"],
        "meet": ["meet", "meet name", "competition"],
        "wind": ["wind", "wind (m/s)"],
        "timing": ["timing", "fat/hand", "hand timed", "hand"],
        "venue": ["venue", "indoor/outdoor", "season type", "course type"],
        "round": ["round", "heat/final"],
        "notes": ["notes", "comments"],
    },
    "workouts": {
        "code": ["athlete id", "id"],
        "full_name": ["name", "athlete", "athlete name"],
        "date": ["date"],
        "workout_type": ["workout type", "type"],
        "description": ["workout description", "description", "workout"],
        "distance_m": ["distance (m)", "distance", "rep distance"],
        "rep_times": ["rep times (s)", "rep times", "times", "splits"],
        "rest_min": ["rest between reps (min)", "rest (min)", "rest"],
        "timing": ["timing"],
        "start": ["start"],
        "fatigue": ["fatigue 1-5", "fatigue"],
        "effort": ["effort %", "effort (%)", "effort"],
        "conditions": ["conditions", "weather"],
        "notes": ["notes"],
        "target_time": ["target time per rep (s)", "target time", "target"],
    },
    "mileage": {
        "code": ["athlete id", "id"],
        "full_name": ["name", "athlete"],
        "week_start": ["week starting (monday)", "week starting", "week start", "week"],
        "miles": ["miles this week", "miles", "mileage"],
        "how_measured": ["how measured"],
        "notes": ["notes"],
    },
}
SHEET_HINTS = {"roster": "roster", "workouts": "log", "mileage": "mileage", "results": "result"}


class ImportError_(ValueError):
    pass


def _norm(s) -> str:
    return re.sub(r"\s+", " ", str(s or "").strip().lower())


def read_table(filename: str, content: bytes, sheet: str | None = None, kind: str | None = None):
    """Return (sheet names, chosen sheet, headers, rows as lists)."""
    name = filename.lower()
    if name.endswith((".xlsx", ".xlsm")):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        except Exception as err:  # noqa: BLE001  (openpyxl raises many types for bad files)
            raise ImportError_("That Excel file couldn't be read.") from err
        names = [ws.title for ws in wb.worksheets if ws.sheet_state == "visible"]
        if sheet is None:
            hint = SHEET_HINTS.get(kind or "", "")
            sheet = next((n for n in names if hint and hint in n.lower()), names[0] if names else None)
        if sheet not in names:
            raise ImportError_(f"No sheet named {sheet!r}.")
        rows = [list(r) for r in wb[sheet].iter_rows(values_only=True)]
    elif name.endswith((".csv", ".txt")):
        text = content.decode("utf-8-sig", errors="replace")
        if looks_like_season_page(text):
            raise ImportError_("This looks like an Athletic.net season page. Use Import > Athletic.net season page "
                               "instead; it reads that layout directly.")
        # Cells copied out of Excel or Google Sheets come with tabs between them.
        tabs = "\t" in next((line for line in text.splitlines() if line.strip()), "")
        rows = list(csv.reader(io.StringIO(text), delimiter="\t" if tabs else ","))
        names, sheet = [], None
    else:
        raise ImportError_("Upload a .csv or .xlsx file.")
    rows = [r for r in rows if any(c not in (None, "") for c in r)]
    if not rows:
        raise ImportError_("The file is empty.")
    if len(rows) > MAX_ROWS:
        raise ImportError_(f"The file has more than {MAX_ROWS} rows; split it up.")
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    return names, sheet, headers, rows[1:]


def suggest_mapping(kind: str, headers: list[str]) -> dict[str, int | None]:
    fields = FIELDS[kind]
    normed = [_norm(h) for h in headers]
    mapping: dict[str, int | None] = {}
    used: set[int] = set()
    for field, aliases in fields.items():
        idx = next((i for a in aliases for i, h in enumerate(normed) if h == a and i not in used), None)
        mapping[field] = idx
        if idx is not None:
            used.add(idx)
    return mapping


def _cell(row, idx):
    if idx is None or idx >= len(row):
        return None
    v = row[idx]
    if isinstance(v, str):
        v = v.strip()
        return v or None
    return v


def _date(v) -> date:
    if isinstance(v, datetime):
        return v.date()
    if isinstance(v, date):
        return v
    if isinstance(v, (int, float)):  # Excel serial date
        return date(1899, 12, 30) + timedelta(days=int(v))
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%b %d, %Y", "%B %d, %Y", "%d-%b-%Y", "%m-%d-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Unrecognised date {v!r} (use YYYY-MM-DD or MM/DD/YYYY)")


def _time(v, event: str | None = None, relay: bool = False) -> float | None:
    """Seconds from a cell. Excel reads a typed 18:05 as five past six in the evening, so a clock time that
    can't be right for the event (or, without one, runs to hours) is read as minutes and seconds."""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, datetime):  # past 24:00, Excel rolls into a date
        v = v - datetime(1899, 12, 31)
    if isinstance(v, (time, timedelta)):
        secs = (v.total_seconds() if isinstance(v, timedelta)
                else v.hour * 3600 + v.minute * 60 + v.second + v.microsecond / 1e6)
        wrong = time_problem(event, secs, relay) if event else secs >= 3600
        return secs / 60 if wrong and secs % 60 == 0 else secs
    return parse_time(str(v).replace(",", "."))


def _split_name(full: str) -> tuple[str, str]:
    full = str(full).strip()
    if "," in full:  # "Last, First"
        last, first = [p.strip() for p in full.split(",", 1)]
        return first, last
    parts = full.split()
    return parts[0], " ".join(parts[1:])


def _key(first, last) -> str:
    return f"{_norm(first)}|{_norm(last)}"


class AthleteIndex:
    """Find roster athletes by team ID or by name."""

    def __init__(self, db: Session, team_id: int):
        athletes = db.scalars(select(Athlete).where(Athlete.team_id == team_id)).all()
        self.by_code = {_norm(a.code): a for a in athletes if a.code}
        self.by_name: dict[str, list[Athlete]] = {}
        for a in athletes:
            self.by_name.setdefault(_key(a.first_name, a.last_name), []).append(a)

        self.team_id = team_id
        self._logged: set[tuple] | None = None
        self._seasons: dict[tuple, int] = {}
        self.athletes = list(athletes)
        self._matcher: NameMatcher | None = None
        self._undated: dict[tuple, list[Mark]] | None = None
        self.added: list[str] = []  # names an import of results put on the roster

    @property
    def matcher(self) -> NameMatcher:
        if self._matcher is None:
            self._matcher = NameMatcher(self.athletes)
        return self._matcher

    def undated(self, db: Session) -> dict[tuple, list[Mark]]:
        """The team's races with estimated dates, by athlete, season, event, kind and time."""
        if self._undated is None:
            self._undated = {}
            for m in db.scalars(select(Mark).join(Athlete, Athlete.id == Mark.athlete_id)
                                .where(Athlete.team_id == self.team_id, Mark.notes.startswith(PREFIX))
                                .order_by(Mark.date, Mark.id)):
                self._undated.setdefault((m.athlete_id, m.season_id, m.event, m.kind, round(m.mark, 2)), []).append(m)
        return self._undated

    def is_new_race(self, db: Session, key: tuple) -> bool:
        """False when (athlete, date, event, kind, time) is already logged or earlier in this file."""
        if self._logged is None:
            rows = db.execute(select(Mark.athlete_id, Mark.date, Mark.event, Mark.kind, Mark.mark)
                              .join(Athlete, Athlete.id == Mark.athlete_id).where(Athlete.team_id == self.team_id))
            self._logged = {(*r[:4], round(r[4], 3)) for r in rows}
        key = (*key[:4], round(key[4], 3))
        if key in self._logged:
            return False
        self._logged.add(key)
        return True

    def season_id(self, db: Session, d: date, venue: str) -> int:
        key = (venue, school_year(d))
        if key not in self._seasons:
            self._seasons[key] = season_for(db, self.team_id, d, venue).id
        return self._seasons[key]

    def add(self, a: Athlete) -> None:
        if a.code:
            self.by_code[_norm(a.code)] = a
        self.by_name.setdefault(_key(a.first_name, a.last_name), []).append(a)
        self.athletes.append(a)
        self._matcher = None

    def find(self, code=None, first=None, last=None) -> Athlete | None:
        if code and _norm(code) in self.by_code:
            return self.by_code[_norm(code)]
        if first:
            found = self.by_name.get(_key(first, last or ""), [])
            if len(found) > 1:
                raise ValueError(f"More than one athlete named {first} {last}; add athlete IDs")
            return found[0] if found else None
        return None


def _names(row, m) -> tuple[str | None, str | None]:
    first, last = _cell(row, m.get("first_name")), _cell(row, m.get("last_name"))
    if not first and _cell(row, m.get("full_name")):
        first, last = _split_name(_cell(row, m.get("full_name")))
    return (str(first) if first else None), (str(last) if last else "")


def _athlete_for(idx: AthleteIndex, row, m) -> Athlete:
    code = _cell(row, m.get("code"))
    first, last = _names(row, m)
    a = idx.find(str(code) if code is not None else None, first, last)
    if a is None:
        who = code or f"{first} {last}".strip() or "(blank)"
        raise ValueError(f"No athlete {who} on the roster (import the roster first)")
    return a


def _result_athlete(db: Session, idx: AthleteIndex, row, m) -> Athlete:
    """The athlete a result belongs to, added to the roster when they're new and the sheet says boys or girls."""
    code = _cell(row, m.get("code"))
    first, last = _names(row, m)
    a = idx.find(str(code) if code is not None else None, first, last)
    if a is not None or not first:
        return a or _athlete_for(idx, row, m)
    name = f"{first} {last}".strip()
    a, several = idx.matcher.match(name)
    if a is not None:
        return a
    close = several or idx.matcher.likely(name, 1)
    if close:
        raise ValueError(f"{name} isn't on the roster. If this is {' or '.join(c.name for c in close)}, use that spelling")
    raw_sex = _cell(row, m.get("sex"))
    if raw_sex is None:
        raise ValueError(f"{name} isn't on the roster. Add a Boys/Girls column to add new athletes from this sheet")
    grad = _grad(_cell(row, m.get("grad_year")))
    a = Athlete(team_id=idx.team_id, first_name=first, last_name=last or "", sex=_sex(raw_sex), grad_year=grad,
                code=str(code) if code is not None else None, active=not graduated(grad, today_local()))
    db.add(a)
    db.flush()
    idx.add(a)
    idx.added.append(a.name)
    return a


def _grad(v) -> int | None:
    grad = int(float(v)) if v not in (None, "") else None
    if grad is not None and not 2000 <= grad <= 2100:
        raise ValueError(f"Grad year {grad} looks wrong")
    return grad


def _truthy(v) -> bool:
    return _norm(v) not in ("no", "n", "false", "0", "inactive", "")


def commit(db: Session, team_id: int, coach_id: int, kind: str, headers, rows, mapping, dry_run=False):
    """Validate and save rows. Returns counts and per-row errors (row numbers as in the sheet)."""
    if kind not in FIELDS:
        raise ImportError_(f"Unknown import type {kind!r}.")
    m = {k: v for k, v in mapping.items() if v is not None and k in FIELDS[kind]}
    for k, v in m.items():
        if not 0 <= v < len(headers):
            raise ImportError_(f"Column {v} for {k} is out of range.")
    required = {"roster": [("sex",)], "results": [("date",), ("event",), ("mark",)],
                "workouts": [("date",), ("workout_type",)], "mileage": [("week_start",), ("miles",)]}[kind]
    who = ("code", "full_name", "first_name")
    missing = [f[0] for f in required if f[0] not in m]
    if not any(k in m for k in who):
        missing.append("name or athlete ID")
    if missing:
        raise ImportError_("Choose a column for: " + ", ".join(missing) + ".")

    idx = AthleteIndex(db, team_id)
    created = updated = skipped = 0
    errors = []
    touched: set[int] = set()
    for i, row in enumerate(rows, start=2):
        try:
            if kind == "results":  # checks everything before adding, so it needs no savepoint (thousands of rows)
                result = _results_row(db, team_id, coach_id, idx, row, m, touched)
            else:
                with db.begin_nested():
                    result = _ROW[kind](db, team_id, coach_id, idx, row, m, touched)
            if result == "created":
                created += 1
            elif result == "updated":
                updated += 1
            else:
                skipped += 1
        except (ValueError, TypeError) as err:
            errors.append({"row": i, "message": str(err)})
    if dry_run:
        db.rollback()
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors[:200],
            "error_count": len(errors), "dry_run": dry_run, "athletes_changed": sorted(touched),
            "athletes_added": len(idx.added), "new_athletes": idx.added[:100]}


def _roster_row(db, team_id, coach_id, idx, row, m, touched):
    first, last = _names(row, m)
    if not first:
        raise ValueError("Missing name")
    if _norm(f"{first} {last or ''}") == "example athlete":
        return "skipped"  # left in from the template
    code = _cell(row, m.get("code"))
    code = str(code) if code is not None else None
    if code and code.upper().startswith("EX-"):
        return "skipped"  # the workout log's example rows
    sex = _sex(_cell(row, m.get("sex")) or "")
    grad = _grad(_cell(row, m.get("grad_year")))
    group = _cell(row, m.get("event_group"))
    raw_active = _cell(row, m.get("active"))
    active = None if raw_active is None else _truthy(raw_active)
    a = idx.find(code, first, last)
    fields = dict(first_name=first, last_name=last or "", sex=sex, grad_year=grad,
                  event_group=str(group) if group is not None else None)
    if a is None:
        a = Athlete(team_id=team_id, code=code, active=active is not False, **fields)
        db.add(a)
        db.flush()
        idx.add(a)
        return "created"
    # A column that isn't in the file (or a blank cell) leaves what the roster already has.
    for k, v in {**fields, "active": active}.items():
        if v not in (None, ""):
            setattr(a, k, v)
    if code:
        a.code = code
    return "updated"


def _results_row(db, team_id, coach_id, idx, row, m, touched):
    if _norm(" ".join(x for x in _names(row, m) if x)) == "example athlete":
        return "skipped"  # left in from the template
    raw_event = _cell(row, m["event"])
    event, relay = parse_event(raw_event)
    mark = _time(_cell(row, m["mark"]), event, relay)
    if mark is None:
        return "skipped"  # DNF, DNS, DQ, blank
    problem = time_problem(event, mark, relay)
    if problem:
        raise ValueError(problem)
    d = _date(_cell(row, m["date"]))
    if d > today_local() + timedelta(days=1):
        raise ValueError(f"The date {d.isoformat()} is in the future")
    if d.year < 2000:
        raise ValueError(f"Check the year in the date {d.isoformat()}")
    venue_raw = _norm(_cell(row, m.get("venue")))
    venue = ("xc" if "xc" in venue_raw or "cross" in venue_raw else
             "indoor" if "indoor" in venue_raw else "outdoor")
    if venue == "xc" and event not in XC_EVENTS:
        raise ValueError(f"Cross country distance must be one of {', '.join(XC_EVENTS)}")
    timing = _norm(_cell(row, m.get("timing")))
    hand = timing in ("hand", "h", "yes", "y", "true", "ht")
    raw_mark = str(_cell(row, m["mark"]) or "")
    if not timing and re.fullmatch(r"\d+(:\d+)?\.\d", raw_mark.strip()) and event in ("55m", "60m", "100m", "200m", "400m"):
        hand = True  # a sprint time to tenths is a hand time
    wind = _cell(row, m.get("wind"))
    wind = float(str(wind).replace("+", "")) if wind not in (None, "", "NWI", "nwi") else None
    meet = _cell(row, m.get("meet"))
    rnd = _cell(row, m.get("round"))
    notes = _cell(row, m.get("notes"))
    # Same athlete, date, event, mark and kind already stored: don't duplicate.
    kind = "relay_split" if relay else "race"
    a = _result_athlete(db, idx, row, m)
    season_id = idx.season_id(db, d, venue)
    guessed = idx.undated(db).get((a.id, season_id, event, kind, round(mark, 2)))
    if guessed:  # already here with an estimated date
        old = guessed.pop(0)
        order = KeepOrder(db, [old], today_local())
        give_date(old, d, str(meet) if meet else None)
        order.after()
        touched.add(a.id)
        return "updated"
    if not idx.is_new_race(db, (a.id, d, event, kind, mark)):
        return "skipped"
    db.add(Mark(athlete_id=a.id, season_id=season_id, date=d, event=event,
                mark=mark, kind=kind, venue=venue, hand_timed=hand, wind=wind,
                meet=str(meet) if meet else None, round=str(rnd) if rnd else None,
                notes=str(notes) if notes else None, source="import", entered_by=coach_id))
    touched.add(a.id)
    return "created"


def _num(v):
    return float(v) if v not in (None, "") else None


def _workouts_row(db, team_id, coach_id, idx, row, m, touched):
    code = _cell(row, m.get("code"))
    if code and str(code).upper().startswith("EX-"):
        return "skipped"
    a = _athlete_for(idx, row, m)
    d = _date(_cell(row, m["date"]))
    reps_raw = _cell(row, m.get("rep_times"))
    reps = []
    if reps_raw is not None:
        parts = [reps_raw] if isinstance(reps_raw, (int, float)) else re.split(r"[,;]", str(reps_raw))
        reps = [_time(p if not isinstance(p, str) else p.strip()) for p in parts if str(p).strip()]
        reps = [r for r in reps if r is not None]
    fatigue = _num(_cell(row, m.get("fatigue")))
    if fatigue is not None and not 1 <= fatigue <= 5:
        raise ValueError("Fatigue must be 1-5")
    effort = _num(str(_cell(row, m.get("effort")) or "").replace("%", "").strip())
    if effort is not None and effort <= 1:
        effort *= 100  # a cell formatted as a percentage
    if effort is not None and not 50 <= effort <= 100:
        raise ValueError("Effort must be 50-100%")
    txt = lambda k: (str(_cell(row, m.get(k))) if _cell(row, m.get(k)) is not None else None)  # noqa: E731
    db.add(Workout(athlete_id=a.id, season_id=season_for(db, team_id, d).id, date=d,
                   workout_type=str(_cell(row, m["workout_type"])), description=txt("description"),
                   distance_m=_num(_cell(row, m.get("distance_m"))), rep_times=reps,
                   target_time=_num(_cell(row, m.get("target_time"))), rest_min=_num(_cell(row, m.get("rest_min"))),
                   timing=txt("timing"), start=txt("start"), fatigue=int(fatigue) if fatigue else None, effort=effort,
                   conditions=txt("conditions"), notes=txt("notes"), source="import", entered_by=coach_id))
    touched.add(a.id)
    return "created"


def _mileage_row(db, team_id, coach_id, idx, row, m, touched):
    code = _cell(row, m.get("code"))
    if code and str(code).upper().startswith("EX-"):
        return "skipped"
    a = _athlete_for(idx, row, m)
    week = _date(_cell(row, m["week_start"]))
    miles = _num(_cell(row, m["miles"]))
    if miles is None:
        return "skipped"
    existing = db.scalar(select(Mileage).where(Mileage.athlete_id == a.id, Mileage.week_start == week))
    how = _cell(row, m.get("how_measured"))
    notes = _cell(row, m.get("notes"))
    if existing:
        existing.miles, existing.how_measured, existing.notes = miles, how, notes
        return "updated"
    db.add(Mileage(athlete_id=a.id, week_start=week, miles=miles, how_measured=how, notes=notes))
    return "created"


_ROW = {"roster": _roster_row, "results": _results_row, "workouts": _workouts_row, "mileage": _mileage_row}
