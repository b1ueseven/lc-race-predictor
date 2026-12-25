"""One meet's results, pasted from wherever they're posted.

Meet results are free to see on Athletic.net and most timing sites, so this works without Athletic.net's paid
Event Progress report. The coach says which meet it is and pastes the page; Gressen keeps the lines with an
athlete from the roster and leaves everyone else's out.

The reader doesn't depend on one site's layout. It needs an event heading ("100 Meters", "Event 5  Girls 1600
Meter Run Varsity"), then lines with an athlete's name and a time, together or on the next lines.

A race already saved with an estimated date gets the meet's date instead of being added again.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from racepred.marks import parse_time

from . import athlete_import as AI
from . import athletic
from .events import XC_EVENTS, time_problem
from .fix_dates import KeepOrder, give_date
from .models import Athlete, Mark
from .race_dates import is_estimated
from .seasons import label, season_for

SOURCE = "meet_results"
MAX_CHARS = 1_000_000
LINES_TO_TIME = 4  # a time can be this many lines under its athlete's name

_SEX = re.compile(r"\b(?:(girls?|women'?s?|womens|female)|(boys?|men'?s?|mens|male))\b", re.I)
_LEAD = re.compile(r"^(?:#\s*\d+\s+|event\s*#?\s*\d+\s*[:.\-]?\s*|(?:girls?|boys?|women'?s?|men'?s?|female|male)\s+|"
                   r"(?:varsity|jv|junior varsity|frosh|freshm[ae]n|soph(?:omore)?|open|novice)\b[\s/\-]*)+", re.I)
_AFTER_TIME = re.compile(r"(?<=\d\.\d\d)[aqQ]\b")  # "11.40a" is electronic timing, "11.52q" qualified
_ROUND = re.compile(r"\b(prelim|semi|final)", re.I)
_ROUND_NAMES = {"prelim": "Prelim", "semi": "Semifinal", "final": "Final"}


@dataclass
class Result:
    line: int
    athlete: Athlete
    event: str
    relay: bool
    mark: float
    hand: bool
    round: str | None = None


@dataclass
class Parsed:
    results: list[Result] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    events: int = 0  # event headings understood


class Finder:
    """The roster athlete named on a line, and where the name ends."""

    def __init__(self, athletes: list[Athlete]):
        self.by_sex = {s: [a for a in athletes if s is None or a.sex == s] for s in (None, "M", "F")}
        self.match = {s: athletic.NameMatcher(who) for s, who in self.by_sex.items()}
        self.words = {s: self._words(who) for s, who in self.by_sex.items()}

    @staticmethod
    def _words(athletes: list[Athlete]) -> dict[str, dict[tuple[str, ...], list[Athlete]]]:
        """Names in both orders, under their first word, so a line isn't compared with the whole roster."""
        out: dict[str, dict[tuple[str, ...], list[Athlete]]] = {}
        for a in athletes:
            toks = athletic._tokens(a.name)
            if len(toks) < 2:
                continue
            for name in {tuple(toks), tuple([*toks[1:], toks[0]])}:
                out.setdefault(name[0], {}).setdefault(name, []).append(a)
        return out

    def find(self, line: str, sex: str | None) -> tuple[list[Athlete], int]:
        """([the athlete], end), ([several], end) when the name fits more than one, or ([], 0)."""
        for cell in re.finditer(r"[^\t|]+?(?=\s{2,}|\t|\||$)", line):
            text = re.sub(r"^\s*\d+[.)]?\s+", "", cell.group()).strip()
            if not re.search(r"[A-Za-z]{2}", text) or re.search(r"\d", text):
                continue
            if text.count(",") == 1:
                last, first = text.split(",")
                text = f"{first.strip()} {last.strip()}"
            if " " not in text:
                continue
            one, several = self.match[sex].match(text)
            if one or several:
                return [one] if one else several, cell.end()
        words = [(m.group(), m.end()) for m in re.finditer(r"[^\s,;|]+", line)]
        toks = [(t, end) for w, end in words for t in athletic._tokens(w)]
        for i, (first, _) in enumerate(toks):
            for name, who in self.words[sex].get(first, {}).items():
                if tuple(t for t, _ in toks[i:i + len(name)]) == name:
                    return who, toks[i + len(name) - 1][1]
        return [], 0


def _heading(line: str):
    """(athletic.Section, sex or None) for an event heading, else None."""
    if len(line) > 90:
        return None
    core = re.sub(r"(?<=\d),(?=\d{3}\b)", "", _LEAD.sub("", line.strip()))
    sec = AI._event_heading(core[:60])
    if sec is None:
        return None
    m = _SEX.search(line)
    return sec, (None if m is None else "F" if m.group(1) else "M")


def parse(text: str, athletes: list[Athlete]) -> Parsed:
    if len(text) > MAX_CHARS:
        raise ValueError("That paste is too long. Paste one meet at a time.")
    out, finder = Parsed(), Finder(athletes)
    section = sex = round_ = None
    both_rounds = False  # the table has a prelim and a final column, so a line with two times is two races
    waiting: Athlete | None = None
    waited = 0
    seen: set[tuple] = set()

    def take(n: int, who: Athlete, part: str) -> bool:
        times = []
        for m in AI._TIME.finditer(part):
            try:
                value = parse_time(m.group(1))
            except ValueError:
                continue
            if value is not None and m.group(2).lower() != "c" and not time_problem(section.event, value, section.relay):
                times.append((value, m.group(2).lower() == "h"))
        if not times:
            return False
        picked = [("Prelim", times[-2]), ("Final", times[-1])] if both_rounds and len(times) > 1 else [(round_, times[-1])]
        for rnd, (value, hand) in picked:
            key = (who.id, section.event, section.relay, value, rnd)
            if key not in seen:
                seen.add(key)
                out.results.append(Result(n, who, section.event, section.relay, value, hand, rnd))
        return True

    for n, raw in enumerate(html.unescape(text).replace("\r\n", "\n").replace("\r", "\n").split("\n"), start=1):
        line = _AFTER_TIME.sub("", athletic.strip_flags(raw.strip()))
        if not line:
            continue
        found = _heading(line)
        if found is not None:
            section, its_sex = found
            sex = its_sex or sex
            word = _ROUND.search(line)
            round_ = _ROUND_NAMES[word.group(1).lower()] if word else None
            both_rounds, waiting = False, None
            out.events += bool(section.event and not section.skip_reason)
            continue
        low = line.lower()
        if len(line) < 40 and (m := _SEX.match(line)) and not AI._TIME.search(line):
            sex = "F" if m.group(1) else "M"
            continue
        if "name" in low.split() or "athlete" in low.split():  # column headings
            both_rounds = "prelim" in low and "final" in low and "seed" not in low
            continue
        if section is None or section.skip_reason or not section.event:
            continue
        if (word := _ROUND.match(line)) and len(line) < 20:
            round_ = _ROUND_NAMES[word.group(1).lower()]
            continue
        who, end = finder.find(line, sex)
        if len(who) > 1:
            out.warnings.append(f"Line {n}: more than one athlete on your roster fits this name, so it was left out ({line[:60]}).")
            waiting = None
        elif who:
            waiting, waited = who[0], 0
            if AI._STATUS.search(line[end:]) or take(n, who[0], line[end:]):
                waiting = None
        elif waiting is not None:
            waited += 1
            if AI._STATUS.search(line) or take(n, waiting, line) or waited >= LINES_TO_TIME:
                waiting = None
    return out


def plan(db: Session, team_id: int, text: str, day: date, venue: str, today: date) -> dict:
    """Read the paste and compare it with what's logged. Saves nothing except a new season row."""
    if day > today:
        raise ValueError("That meet hasn't happened yet. Check the date.")
    if day.year < 2000:
        raise ValueError("Check the year in the date.")
    athletes = list(db.scalars(select(Athlete).where(Athlete.team_id == team_id)))
    if not athletes:
        raise ValueError("Your roster is empty. Import your roster or a season first, so Gressen knows whose results to keep.")
    parsed = parse(text, athletes)
    season = season_for(db, team_id, day, venue)
    ids = {r.athlete.id for r in parsed.results}
    saved: dict[tuple, list[Mark]] = {}
    for m in db.scalars(select(Mark).where(Mark.athlete_id.in_(ids), Mark.season_id == season.id).order_by(Mark.date)):
        saved.setdefault((m.athlete_id, m.event, m.kind), []).append(m)
    rows, used = [], set()
    warnings = list(parsed.warnings)
    for r in parsed.results:
        if venue == "xc" and r.event not in XC_EVENTS:
            warnings.append(f"Line {r.line}: cross country results are kept for 5K, 6K and 8K races only.")
            continue
        kind = "relay_split" if r.relay else "race"
        same = [m for m in saved.get((r.athlete.id, r.event, kind), []) if m.id not in used and abs(m.mark - r.mark) < 0.005]
        match = next((m for m in same if m.date == day and not is_estimated(m.notes)), None)
        status = "already" if match else "new"
        if match is None:
            match = next((m for m in same if is_estimated(m.notes)), None) or next(
                (m for m in same if m.source == athletic.SOURCE), None)
            status = "adds_date" if match else "new"
        if match is not None:
            used.add(match.id)
        rows.append({"line": r.line, "athlete_id": r.athlete.id, "name": r.athlete.name, "sex": r.athlete.sex,
                     "event": r.event, "relay": r.relay, "mark": r.mark, "hand_timed": r.hand, "round": r.round,
                     "status": status, "was": match.date.isoformat() if match and status == "adds_date" else None,
                     "_result": r, "_match": match, "_season_id": season.id})
    if not parsed.events:
        warnings.insert(0, "No event headings found. Copy the page from the first event's name, such as \"100 Meters\".")
    elif not rows:
        warnings.insert(0, "No one on your roster was found in these results.")
    return {"season": label(season), "races": rows, "warnings": list(dict.fromkeys(warnings))[:50],
            **{k: sum(x["status"] == k for x in rows) for k in ("new", "adds_date", "already")}}


def public(p: dict) -> dict:
    return {**p, "races": [{k: v for k, v in r.items() if not k.startswith("_")} for r in p["races"]]}


def save(db: Session, team_id: int, coach_id: int, text: str, day: date, meet: str | None, venue: str, today: date,
         skip: set[tuple[int, str, float]]) -> dict:
    """skip: (athlete id, event, time) of the races the coach unticked."""
    p = plan(db, team_id, text, day, venue, today)
    rows = [r for r in p["races"] if (r["athlete_id"], r["event"], r["mark"]) not in skip]
    order = KeepOrder(db, [r["_match"] for r in rows if r["status"] == "adds_date"], today)
    touched = set()
    for row in rows:
        r: Result = row["_result"]
        if row["status"] == "already":
            row["_match"].meet = row["_match"].meet or meet
            continue
        if row["status"] == "adds_date":
            give_date(row["_match"], day, meet)
            row["_match"].round = row["_match"].round or r.round
        else:
            db.add(Mark(athlete_id=r.athlete.id, season_id=row["_season_id"], date=day, event=r.event, mark=r.mark,
                        kind="relay_split" if r.relay else "race", venue=venue, hand_timed=r.hand, meet=meet,
                        round=r.round, source=SOURCE, entered_by=coach_id))
        touched.add(r.athlete.id)
    order.after()
    db.flush()
    return {"season": p["season"], "created": sum(r["status"] == "new" for r in rows),
            "dates_added": sum(r["status"] == "adds_date" for r in rows),
            "already_entered": sum(r["status"] == "already" for r in rows), "athletes_changed": sorted(touched)}
