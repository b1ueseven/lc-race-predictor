"""Load other teams' Athletic.net season pages as de-identified model data.

The coach copies a team's "Event Progress" season page by hand (no
scraping) and saves it as a text file. Team and sex come from a first-line
label such as

    Team: Mead | Season: 2025 | Boys

or from the file name ("Boys Lake Stevens Event Progress.txt",
"Mead_2025_Boys.txt"). One file may hold several seasons, each starting
with its "2025 Event Progress" line. Each event block on the page is a header
("100 Meters"), a column line ("Age Gr Athlete PB SB"), then one line per
athlete followed by that athlete's marks in the event, oldest first.
Hand times end in "h"; marks Athletic.net converted (from another timing
or distance) end in "c". The page has no dates or meet names.

What this loader does with it:

* Names never reach the database. Each athlete becomes a keyed hash of
  team + normalised name (HMAC-SHA256 with a secret salt kept beside the
  raw files, outside the repo), so the same kid links across seasons and
  the code can't be reversed by hashing a list of names.
* Marks get estimated dates: an athlete's marks in one event are spread
  evenly, in page order, from the first to the last meet on the page's
  "Meets" list when it was copied, else across Mar 15 - May 31.
  Order inside an event is right; order between events is approximate.
  Marks from earlier seasons are always earlier.
* Rows are tagged source 'athletic.net_manual' with
  commercial_use='unconfirmed', so the whole source can be dropped with
  racepred.db.delete_source if the licence answer is no.
* Relay splits (flying starts), relay teams, field events and adaptive
  divisions (Unified, Ambulatory, ...) are skipped.
* This is model training data only. It never touches the coach app.

Usage:
    python -m racepred.ingest.athletic_season --raw /mnt/project-files/data/athletic-seasons/raw \
        --db data/hs_athletic.db

Use its own database file (not the NRCD one), so NRCD fits stay NRCD-only.

Each run rebuilds the whole source from the raw folder, so re-saving a
page and running again never double counts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import re
import secrets
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from racepred.db import connect, delete_source, ensure_event, init_db
from racepred.ingest.athletic_xc import GridPage, is_bests, is_grid, parse_bests_file, parse_grid_file
from racepred.marks import parse_time

SOURCE_ID = "athletic.net_manual"
SOURCE = {
    "source_id": SOURCE_ID,
    "name": "Athletic.net team season pages, copied by hand",
    "licence": "Athletic.net terms; commercial use not confirmed",
    "commercial_use": "unconfirmed",
    "url": "https://www.athletic.net",
    "notes": (
        "High school outdoor track (mostly Washington). Copied by hand by the coach; no scraping. "
        "Athletes are keyed hashes of team + name (no names stored). Dates are estimated "
        "from race order within each event (round column holds 'est k/n'). Remove with "
        "delete_source if Athletic.net does not allow this use."
    ),
}

SEASON_WINDOW = ((3, 15), (5, 31))  # outdoor meet weeks (month, day)

# Header text (lower case, "meters" removed) -> event code. Running events only.
_EVENT_WORDS = {
    "100": "100m", "200": "200m", "300": "300m", "400": "400m", "800": "800m",
    "1500": "1500m", "1600": "1600m", "3000": "3000m", "3200": "3200m", "mile": "mile",
    "1 mile": "mile", "2 mile": "2mile", "2 miles": "2mile", "two mile": "2mile", "5000": "5000m",
}
_SKIP_DIVISIONS = ("unified", "ambulatory", "wheelchair", "seated", "para", "adaptive")
_FIELD_WORDS = ("shot", "discus", "javelin", "hammer", "jump", "vault", "throw", "weight",
                "pentathlon", "heptathlon", "decathlon", "walk")

_LABEL = re.compile(
    r"team\s*:\s*(?P<team>[^|]+?)\s*(?:\|\s*season\s*:\s*(?P<year>\d{4})\s*)?\|\s*"
    r"(?P<sex>boys?|girls?|men|women|mens|womens)\b",
    re.IGNORECASE,
)
# File names: "Mead_2025_Boys", "Boys Lake Stevens Event Progress", "Lake Stevens Girls".
_FILE_NAMES = (
    re.compile(r"^(?P<team>.+?)[_ ]+(?P<year>20\d\d)[_ ]+(?P<sex>boys?|girls?)$", re.IGNORECASE),
    re.compile(r"^(?P<sex>boys?|girls?)[_ ]+(?P<team>.+?)(?:[_ ]+(?P<year>20\d\d))?(?:[_ ]+(?:outdoor[_ ]+)?(?:event[_ ]+)?progress)?$",
               re.IGNORECASE),
    re.compile(r"^(?P<team>.+?)(?:[_ ]+(?P<year>20\d\d))?[_ ]+(?P<sex>boys?|girls?)(?:[_ ]+(?:outdoor[_ ]+)?(?:event[_ ]+)?progress)?$",
               re.IGNORECASE),
)
_MEET_ROW = re.compile(r"^(\d{1,2})/(\d{1,2})\t")
_SEASON_HEADER = re.compile(r"^\s*(20\d\d)\s+(?:(outdoor|indoor)\s+)?event progress\s*$", re.IGNORECASE)
_MARK = re.compile(r"^\d{1,2}(?::\d{2}){0,2}(?:\.\d{1,3})?\s*[hHcC]?$")
_FIELDISH = re.compile(r"^\d[\d:.\-'\"\s]*m?$")
_TOKEN = re.compile(r"^(?:\d[\d:.\-'\"]*[hHcCwWm]?|NT|NH|ND|NM|--|—)$")
_STATUS = {"DNF", "DNS", "DQ", "NT", "SCR", "FS", "NM"}


class LabelError(ValueError):
    pass


@dataclass
class PageAthlete:
    name: str
    grade: int | None
    # (seconds, flag): flag "" = as timed, "h" = hand timed, "c" = converted by Athletic.net
    marks: list[tuple[float, str]] = field(default_factory=list)


@dataclass
class Section:
    header: str
    event: str | None = None
    skip_reason: str | None = None
    athletes: list[PageAthlete] = field(default_factory=list)


@dataclass
class Page:
    team: str
    year: int
    sex: str  # 'M' or 'F'
    sections: list[Section]
    warnings: list[str]
    page_year: int | None = None  # year printed on the page ("2025 Event Progress"), if any
    meet_days: list[dt.date] = field(default_factory=list)  # from the page's "Meets" list, if copied

    @property
    def window(self) -> tuple[dt.date, dt.date]:
        """Season span for estimated dates: first to last meet on the page's meet list,
        else the usual outdoor meet weeks."""
        days = [d for d in self.meet_days if d.month in (2, 3, 4, 5, 6)]
        if len(days) >= 2 and min(days) < max(days):
            return min(days), max(days)
        (m0, d0), (m1, d1) = SEASON_WINDOW
        return dt.date(self.year, m0, d0), dt.date(self.year, m1, d1)

    @property
    def used(self) -> list[Section]:
        return [s for s in self.sections if s.event and not s.skip_reason]


# ---- label -----------------------------------------------------------------------

def _sex(word: str) -> str:
    return "F" if word.lower().startswith(("g", "w", "f")) else "M"


def parse_label(first_line: str, file_stem: str | None = None) -> tuple[str, int | None, str]:
    """(team, season year or None, 'M'/'F') from the label line, else from the file name.

    The year may be missing: then each "20XX Event Progress" header in the
    text gives the season of the part below it.
    """
    m = _LABEL.search(first_line or "")
    if not m and file_stem:
        stem = re.sub(r"\s+", " ", file_stem.strip())
        m = next((x for x in (r.match(stem) for r in _FILE_NAMES) if x), None)
    if not m:
        raise LabelError(
            "Missing label. Put 'Team: <name> | Season: <year> | Boys' (or Girls) on the first line, "
            "or name the file like 'Boys Lake Stevens Event Progress'."
        )
    team = re.sub(r"[_]+", " ", m["team"]).strip()
    return team, int(m["year"]) if m["year"] else None, _sex(m["sex"])


# ---- page --------------------------------------------------------------------------

def classify_header(line: str) -> Section:
    sec = Section(header=line)
    low = line.lower().strip()
    if any(re.search(rf"\b{w}\b", low) for w in _SKIP_DIVISIONS):
        sec.skip_reason = "adaptive division"
    elif any(w in low for w in _FIELD_WORDS):
        sec.skip_reason = "field event"
    elif "split" in low:
        sec.skip_reason = "relay split"
    elif "relay" in low or re.search(r"\b4\s*x\s*\d", low) or low.startswith(("smr", "dmr")):
        sec.skip_reason = "relay team"
    elif "hurdle" in low or "steeple" in low:
        sec.skip_reason = "hurdles/steeple (not modelled yet)"
    else:
        key = re.sub(r"\b(meters?|metres?|run)\b", "", low)
        key = re.sub(r"(?<=\d)\s*m\b", "", key)
        key = re.sub(r"\s+", " ", key).strip()
        if key in _EVENT_WORDS:
            sec.event = _EVENT_WORDS[key]
        else:
            sec.skip_reason = "not a running event"
    return sec


def _athlete_line(line: str) -> PageAthlete | None:
    """'[age] [grade] Name PB SB' -> PageAthlete, or None when the line isn't one."""
    tokens = line.split()
    if len(tokens) < 3 or not (_TOKEN.match(tokens[-1]) and _TOKEN.match(tokens[-2])):
        return None
    body = tokens[:-2]
    nums = []
    while body and body[0].isdigit() and len(nums) < 2:
        nums.append(int(body.pop(0)))
    if not body or not any(ch.isalpha() for ch in " ".join(body)):
        return None
    grade = nums[-1] if nums and 6 <= nums[-1] <= 12 else None
    return PageAthlete(name=" ".join(body), grade=grade)


def parse_file(text: str, file_stem: str | None = None) -> list[Page]:
    """Every season in one file: split on "20XX Event Progress" headers."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    first = next((l for l in lines if l.strip()), "")
    team, year, sex = parse_label(first, file_stem)
    if _LABEL.search(first):
        lines = lines[lines.index(first) + 1:]
    chunks: list[tuple[int | None, list[str]]] = [(None, [])]
    for line in lines:
        m = _SEASON_HEADER.match(line)
        if m:
            # Indoor seasons are not outdoor track: keep them out (year 0 marks a dropped chunk).
            chunks.append((0 if (m.group(2) or "").lower() == "indoor" else int(m.group(1)), []))
        else:
            chunks[-1][1].append(line)
    chunks = [c for c in chunks if any(l.strip() for l in c[1])]
    pages = []
    for page_year, body in chunks:
        if page_year == 0:
            continue
        season = page_year or year
        if page_year is None and len(chunks) > 1 and not _parse_season(body, team, 2000, sex).used:
            continue  # page noise (site menus) above the first season
        if season is None:
            raise LabelError("No season found: add 'Season: <year>' to the label or keep the "
                             "'20XX Event Progress' line from the page.")
        page = _parse_season(body, team, season, sex)
        if year is not None and page_year is not None and page_year != year:
            page.warnings.append(f"Label says {year} but the page says {page_year} Event Progress.")
        page.page_year = page_year
        pages.append(page)
    return pages


def parse_page(text: str, file_stem: str | None = None) -> Page:
    """A file holding one season."""
    pages = parse_file(text, file_stem)
    if len(pages) != 1:
        raise LabelError(f"Expected one season, found {len(pages)}.")
    return pages[0]


def _parse_season(lines: list[str], team: str, year: int, sex: str) -> Page:
    sections: list[Section] = []
    warnings: list[str] = []
    current: Section | None = None
    athlete: PageAthlete | None = None
    meet_days: list[dt.date] = []
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        meet = _MEET_ROW.match(raw.lstrip())
        if meet and current is not None and current.header.strip().lower() == "meets":
            try:
                meet_days.append(dt.date(year, int(meet.group(1)), int(meet.group(2))))
            except ValueError:
                pass
            continue
        low = line.lower()
        if low in ("mens", "womens", "men", "women", "boys", "girls"):
            continue
        if ("athlete" in low or "team members" in low) and ("pb" in low.split() or "sb" in low.split()):
            continue  # column headings
        if _MARK.match(line) or _FIELDISH.match(line) or line.upper() in _STATUS:
            if current is None or current.skip_reason or athlete is None:
                continue
            if line.upper() in _STATUS:
                continue
            try:
                flag = line[-1].lower() if line[-1] in "hHcC" else ""
                value = parse_time(line.rstrip("hHcC").strip())
            except ValueError:
                warnings.append(f"{current.header}: couldn't read the mark {line!r}")
                continue
            if value is not None:
                athlete.marks.append((value, flag))
            continue
        found = _athlete_line(line)
        if found is not None:
            athlete = None
            if current is not None and not current.skip_reason:
                athlete = found
                current.athletes.append(found)
            continue
        if "\t" in raw.strip("\t\r\n ") and current is not None:
            # A tabbed row that isn't an athlete line: never let it end the event block.
            if not current.skip_reason:
                warnings.append(f"{current.header}: couldn't read a row; skipped it")
            athlete = None
            continue
        current, athlete = classify_header(line), None
        sections.append(current)
    if not any(s.event and not s.skip_reason for s in sections):
        warnings.append("No running events found on this page.")
    return Page(team, year, sex, sections, warnings, meet_days=meet_days)


# ---- identity ------------------------------------------------------------------

_SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}
_TEAM_NOISE = {"high", "school", "hs", "senior", "sr", "the", "track", "field", "and", "xc"}


def normalise_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[^a-z\s\-']", " ", s).replace("'", "")
    toks = [t for t in re.split(r"[\s\-]+", s) if t]
    while len(toks) > 2 and toks[-1] in _SUFFIXES:
        toks.pop()
    return " ".join(toks)


def normalise_team(team: str) -> str:
    s = unicodedata.normalize("NFKD", team).encode("ascii", "ignore").decode().lower()
    toks = [t for t in re.split(r"[^a-z0-9]+", s) if t and t not in _TEAM_NOISE]
    return " ".join(toks) or s.strip()


def athlete_key(salt: bytes, team: str, name: str) -> str:
    msg = f"{normalise_team(team)}|{normalise_name(name)}".encode()
    return hmac.new(salt, msg, hashlib.sha256).hexdigest()[:20]


def team_key(salt: bytes, team: str) -> str:
    return hmac.new(salt, normalise_team(team).encode(), hashlib.sha256).hexdigest()[:12]


def load_salt(path: Path) -> bytes:
    """Read the secret salt, creating it on first use. Keep it beside the raw files, never in git."""
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32))
    return bytes.fromhex(path.read_text().strip())


# ---- dates ---------------------------------------------------------------------

def estimated_dates(year: int, n: int, window: tuple[dt.date, dt.date] | None = None) -> list[dt.date]:
    """n dates spread evenly through the season window (default: outdoor meet weeks of `year`)."""
    (m0, d0), (m1, d1) = SEASON_WINDOW
    start, end = window or (dt.date(year, m0, d0), dt.date(year, m1, d1))
    span = (end - start).days
    return [start + dt.timedelta(days=round(span * (i + 0.5) / n)) for i in range(n)]


# ---- loading -------------------------------------------------------------------

@dataclass
class Row:
    athlete: str
    team: str
    sex: str
    year: int
    grade: int | None
    date: dt.date
    event: str
    mark: float
    flag: str  # "", "h" hand timed, "c" converted
    order: str
    meet: str | None = None  # cross country only: real meet name (track dates are estimated)
    venue: str = "outdoor"

    @property
    def hand(self) -> bool:
        return self.flag == "h"


def page_rows(page: Page, salt: bytes) -> list[Row]:
    rows = []
    tkey = team_key(salt, page.team)
    for sec in page.used:
        for a in sec.athletes:
            if not a.marks:
                continue
            key = athlete_key(salt, page.team, a.name)
            for i, (day, (mark, flag)) in enumerate(zip(estimated_dates(page.year, len(a.marks), page.window), a.marks)):
                rows.append(Row(key, tkey, page.sex, page.year, a.grade, day, sec.event, mark, flag,
                                f"est {i + 1}/{len(a.marks)}"))
    return rows


def grid_rows(page: GridPage, salt: bytes) -> list[Row]:
    """Cross country rows: real meet dates from the page's Meet List."""
    tkey = team_key(salt, page.team)
    rows = []
    for r in page.runners:
        key = athlete_key(salt, page.team, r.name)
        for col, mark, event in r.cells:
            day, meet = page.meets[col]
            rows.append(Row(key, tkey, page.sex, page.year, r.grade, day, f"xc:{event}", mark, "",
                            f"meet {col + 1}", meet, "xc"))
    return rows


def _size(page) -> int:
    if isinstance(page, GridPage):
        return page.n_marks
    return sum(len(a.marks) for sec in page.used for a in sec.athletes)


_XC_WORDS = re.compile(r"[_ ]+(?:xc|cross[_ ]+country|results[_ ]+grid)\b", re.IGNORECASE)


def read_raw(raw_dir: Path) -> tuple[list[Page], list[str]]:
    """Every season page in the folder. A season found twice (pasted twice, or in two
    files) is kept once: the copy with more marks, which is the more complete one."""
    kept: dict[tuple, tuple[Page, str]] = {}
    problems = []
    for path in sorted(raw_dir.glob("*.txt")):
        text = path.read_text(encoding="utf-8", errors="replace")
        try:
            if is_bests(text):
                # "Sehome XC": the Season Bests page holds boys and girls together.
                team = re.sub(r"\b(?:boys?|girls?|mens?|womens?)\b", " ", _XC_WORDS.sub("", path.stem),
                              flags=re.IGNORECASE)
                team = re.sub(r"[_\s]+", " ", team).strip()
                if not team:
                    raise LabelError("Name the file after the team, like 'Sehome XC'.")
                found = parse_bests_file(text, team)
            elif is_grid(text):
                # "Boys Lewis and Clark XC": the same team and sex label as the track file.
                team, _, sex = parse_label("", _XC_WORDS.sub("", path.stem))
                found = parse_grid_file(text, team, sex)
            else:
                found = parse_file(text, path.stem)
        except LabelError as e:
            problems.append(f"{path.name}: {e}")
            continue
        for page in found:
            kind = "xc" if isinstance(page, GridPage) else "track"
            ident = (normalise_team(page.team), page.year, page.sex, kind)
            if ident in kept:
                other, where = kept[ident]
                same = _size(other) == _size(page)
                problems.append(f"{path.name}: {page.year}{' XC' if kind == 'xc' else ''} appears twice ({where}); "
                                + ("identical copies, kept one" if same else "kept the copy with more marks"))
                if (_size(page), len(getattr(page, "meet_days", page_meets(page)))) <= \
                        (_size(other), len(getattr(other, "meet_days", page_meets(other)))):
                    continue
            kept[ident] = (page, path.name)
            problems += [f"{path.name} {page.year}{' XC' if kind == 'xc' else ''}: {w}" for w in page.warnings]
    return [p for p, _ in kept.values()], problems


def page_meets(page) -> list:
    return page.meets if isinstance(page, GridPage) else page.meet_days


def grade_conflicts(rows: list[Row]) -> int:
    """Athletes whose grades don't line up across seasons (likely two kids with one name)."""
    grad = defaultdict(set)
    for r in rows:
        if r.grade:
            grad[r.athlete].add(r.year + 12 - r.grade)
    return sum(1 for g in grad.values() if max(g) - min(g) > 0)


def load(raw_dir: Path, db_path: Path, salt_path: Path | None = None) -> dict:
    """Rebuild the athletic.net_manual source from every page in raw_dir."""
    salt = load_salt(salt_path or raw_dir.parent / "salt.txt")
    pages, problems = read_raw(raw_dir)
    rows = [r for p in pages
            for r in (grid_rows(p, salt) if isinstance(p, GridPage) else page_rows(p, salt))]

    conn = connect(db_path)
    init_db(conn)
    delete_source(conn, SOURCE_ID)
    conn.execute(
        "INSERT INTO data_source (source_id, name, licence, commercial_use, url, notes, loaded_at) "
        "VALUES (:source_id, :name, :licence, :commercial_use, :url, :notes, :loaded_at) "
        "ON CONFLICT (source_id) DO UPDATE SET name = excluded.name, licence = excluded.licence, "
        "commercial_use = excluded.commercial_use, url = excluded.url, notes = excluded.notes, "
        "loaded_at = excluded.loaded_at",
        {**SOURCE, "loaded_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")},
    )
    team_ids, athlete_ids, meet_ids = {}, {}, {}
    for r in rows:
        if r.team not in team_ids:
            team_ids[r.team] = conn.execute(
                "INSERT INTO team (source_id, source_team_id, name, level, state) "
                "VALUES (?, ?, ?, 'high_school', NULL)", (SOURCE_ID, r.team, f"team {r.team}")).lastrowid
        if r.athlete not in athlete_ids:
            athlete_ids[r.athlete] = conn.execute(
                "INSERT INTO athlete (source_id, source_athlete_id, sex) VALUES (?, ?, ?)",
                (SOURCE_ID, r.athlete, r.sex)).lastrowid
        mkey = (r.team, r.year, r.sex, r.venue, r.meet, r.date if r.meet else None)
        if mkey not in meet_ids and r.meet:
            meet_ids[mkey] = conn.execute(
                "INSERT INTO meet (source_id, source_meet_id, name, start_date, end_date, venue_type, state) "
                "VALUES (?, ?, ?, ?, ?, 'xc', NULL)",
                (SOURCE_ID, f"{r.team}:xc:{r.year}:{r.sex}:{r.order}", r.meet, r.date.isoformat(),
                 r.date.isoformat())).lastrowid
        elif mkey not in meet_ids:
            meet_ids[mkey] = conn.execute(
                "INSERT INTO meet (source_id, source_meet_id, name, start_date, end_date, venue_type, state) "
                "VALUES (?, ?, ?, ?, ?, 'outdoor', NULL)",
                (SOURCE_ID, f"{r.team}:{r.year}:{r.sex}", f"season {r.year} (dates estimated)",
                 f"{r.year}-03-15", f"{r.year}-05-31")).lastrowid
        ensure_event(conn, r.event)
    counter = Counter()
    for r in rows:
        counter[(r.athlete, r.year, r.event)] += 1
        n = counter[(r.athlete, r.year, r.event)]
        mkey = (r.team, r.year, r.sex, r.venue, r.meet, r.date if r.meet else None)
        conn.execute(
            "INSERT INTO result (source_id, source_result_id, athlete_id, team_id, meet_id, event_code, "
            "event_date, round, mark, raw_mark, status, timing, grade) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ok', ?, ?)",
            (SOURCE_ID, f"{r.athlete}:{r.year}:{r.event}:{n}", athlete_ids[r.athlete], team_ids[r.team],
             meet_ids[mkey], r.event, r.date.isoformat(), r.order, r.mark,
             f"{r.mark:.2f}{r.flag}",
             "hand" if r.hand else "unknown", str(r.grade) if r.grade else None),
        )
    conn.commit()
    conn.close()
    return {"pages": pages, "rows": rows, "problems": problems}


def tally(result: dict) -> str:
    pages, rows = result["pages"], result["rows"]
    teams = {normalise_team(p.team) for p in pages}
    by_season = Counter((p.year, p.sex) for p in pages if not isinstance(p, GridPage))
    by_xc = Counter((p.year, p.sex) for p in pages if isinstance(p, GridPage))
    seasons_per_kid = defaultdict(set)
    for r in rows:
        seasons_per_kid[r.athlete].add(r.year)
    multi = sum(1 for s in seasons_per_kid.values() if len(s) > 1)
    ev = Counter(r.event for r in rows if not r.flag)
    lines = [
        f"{len(pages)} pages, {len(teams)} teams, {len(seasons_per_kid)} athletes "
        f"({multi} seen in 2+ seasons), {len(rows)} races ({sum(r.flag == 'h' for r in rows)} hand-timed, "
        f"{sum(r.flag == 'c' for r in rows)} converted)",
        "pages by season: " + ", ".join(f"{y} {'boys' if s == 'M' else 'girls'} {n}"
                                         for (y, s), n in sorted(by_season.items())),
        "races as timed (not hand/converted) by event: " + ", ".join(f"{e} {n}" for e, n in sorted(ev.items())),
        f"grade mismatches across seasons (possible same-name kids): {grade_conflicts(rows)}",
    ]
    if by_xc:
        xc = [r for r in rows if r.venue == "xc"]
        lines.insert(2, "cross country seasons: " + ", ".join(
            f"{y} {'boys' if s == 'M' else 'girls'} {n}" for (y, s), n in sorted(by_xc.items()))
            + f" ({len(xc)} races, {len({r.athlete for r in xc})} runners, "
            + f"{len({r.athlete for r in xc} & {r.athlete for r in rows if r.venue != 'xc'})} also on a track page)")
    skipped = Counter(s.skip_reason for p in pages for s in getattr(p, "sections", []) if s.skip_reason)
    if skipped:
        lines.append("skipped sections: " + ", ".join(f"{k} {n}" for k, n in skipped.most_common()))
    lines += result["problems"]
    return "\n".join(lines)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--raw", type=Path, required=True, help="folder of labelled .txt season pages")
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--salt", type=Path, help="salt file (default: <raw>/../salt.txt)")
    args = ap.parse_args(argv)
    result = load(args.raw, args.db, args.salt)
    print(tally(result))


if __name__ == "__main__":
    main()
