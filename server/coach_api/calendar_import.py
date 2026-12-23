"""Bring a team's meets in from a calendar: Athletic.net's subscribe link, its downloaded .ics file, or a pasted schedule.

Only what a coach can export, copy or subscribe to is read. Athletic.net's pages are never scraped and no
Athletic.net login is asked for. The link is fetched when a coach presses the button and once a week (calendar_check.py).

Importing again never duplicates a meet, deletes one, or touches entries, relays, notes, venue or the
championship tick. match() pairs each calendar row with a meet already in the app:

1. the calendar's own id for the event, remembered from the last import (table meet_calendar_refs);
2. the same day and the same name;
3. the same day and a similar name ("League Meet" / "League Meet @ Mead"): the coach confirms;
4. the same name on another day within MOVED_DAYS, if the meet is still ahead: probably moved, the coach confirms.

A name or date a coach changed in the app stays, unless the calendar's own value changed since the last import.
"""

from __future__ import annotations

import hashlib
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from difflib import SequenceMatcher
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .models import CoachPick, Mark, Meet, MeetCalendarRef, MeetEntry
from .seasons import school_year

HOSTS = ("athletic.net", "calendar.google.com")  # the server only ever fetches from these
MAX_BYTES = 2_000_000
TIMEOUT = 8  # seconds
MAX_ROWS = 400
MOVED_DAYS = 21

FALLBACK = ("On Athletic.net choose Download calendar instead and pick that file here, or paste the schedule.")


class CalendarError(ValueError):
    """A problem to show the coach as it is."""


@dataclass(frozen=True)
class Row:
    name: str
    date: date
    end_date: date | None = None  # last day, for a meet of more than one day
    location: str | None = None
    uid: str | None = None
    cancelled: bool = False
    check: str | None = None  # something about the row the coach should look at


# ---------- The link ----------

def clean_url(raw: str) -> str:
    """The https address of a calendar link (webcal:// is the same address under another name), if we may fetch it."""
    url = re.sub(r"^webcals?://", "https://", raw.strip(), flags=re.I)
    url = re.sub(r"^http://", "https://", url, flags=re.I)
    try:
        parts = urlsplit(url)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        raise CalendarError("That link doesn't look right. Copy it again.") from None
    if parts.scheme != "https" or parts.username or parts.password or port not in (None, 443):
        raise CalendarError("That link doesn't look right. Copy it again.")
    if not any(host == h or host.endswith("." + h) for h in HOSTS):
        raise CalendarError("Links from Athletic.net and Google Calendar work here. For another calendar, "
                            "download its .ics file and pick that file, or paste the schedule.")
    if (not raw.strip().lower().startswith("webcal")
            and re.match(r"/(team|athlete|trackandfield|crosscountry)/", parts.path, re.I)
            and not re.search(r"ical|\.ics|calendar", parts.path + "?" + parts.query, re.I)):
        raise CalendarError("That's the link to a web page, not to its calendar. On the team page open Electronic "
                            "Calendar Options, then copy the Subscribe to calendar link.")
    return url


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return super().redirect_request(req, fp, code, msg, headers, clean_url(urljoin(req.full_url, newurl)))


def fetch(url: str) -> str:
    """The calendar behind a link. Raises CalendarError with what to do instead."""
    request = urllib.request.Request(clean_url(url), headers={
        "User-Agent": "coach-app-calendar/1.0", "Accept": "text/calendar, */*;q=0.5"})
    try:
        with urllib.request.build_opener(_SafeRedirect).open(request, timeout=TIMEOUT) as r:
            body = r.read(MAX_BYTES + 1)
    except CalendarError:
        raise
    except urllib.error.HTTPError as err:
        raise CalendarError(f"The calendar site turned the link down (error {err.code}). {FALLBACK}") from None
    except (OSError, ValueError):
        raise CalendarError(f"Couldn't reach the calendar site. Try again in a minute. {FALLBACK}") from None
    if len(body) > MAX_BYTES:
        raise CalendarError("That calendar is too large to import.")
    text = body.decode("utf-8", "replace")
    if not is_ics(text):
        raise CalendarError(f"That link didn't return a calendar. {FALLBACK}")
    return text


# ---------- An .ics calendar ----------

def is_ics(text: str) -> bool:
    return "BEGIN:VCALENDAR" in text[:2000].upper()


def _unescape(v: str) -> str:
    v = re.sub(r"\\([nN,;\\])", lambda m: " " if m[1] in "nN" else m[1], v)
    return re.sub(r"\s+", " ", v).strip()


def _ics_day(value: str) -> tuple[date, bool]:
    """(day, whether it is a whole-day value). UTC times are read in the team's time zone."""
    m = re.fullmatch(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)?(Z)?)?", value.strip())
    if not m:
        raise ValueError(value)
    y, mo, d = int(m[1]), int(m[2]), int(m[3])
    if m[4] is None:
        return date(y, mo, d), True
    if m[7]:
        at = datetime(y, mo, d, int(m[4]), int(m[5]), tzinfo=timezone.utc)
        return at.astimezone(ZoneInfo(settings.team_timezone)).date(), False
    return date(y, mo, d), False


def parse_ics(text: str) -> list[Row]:
    lines = re.sub(r"\r?\n[ \t]", "", text).splitlines()  # long lines are folded onto the next one
    athletic_net = bool(re.search(r"^PRODID:.*athletic\.net", text, re.I | re.M))
    rows: list[Row] = []
    event: dict[str, str] | None = None
    nested = 0  # inside an alarm or another part of an event
    for line in lines:
        # The value starts at the first colon outside quotes (a parameter may hold one: TZID="GMT-08:00").
        m = re.match(r'([A-Za-z0-9-]+)((?:;[^=:;]+=(?:"[^"]*"|[^:;]*))*):(.*)$', line)
        if not m:
            continue
        key, value = m[1].upper(), m[3]
        if key == "BEGIN":
            if value.strip().upper() == "VEVENT":
                event, nested = {}, 0
            elif event is not None:
                nested += 1
        elif key == "END":
            if value.strip().upper() == "VEVENT":
                if event is not None:
                    row = _ics_row(event, athletic_net)
                    if row:
                        rows.append(row)
                event = None
            elif event is not None:
                nested -= 1
        elif event is not None and not nested:
            event.setdefault(key, value)
    return rows


def _ics_row(event: dict[str, str], athletic_net: bool = False) -> Row | None:
    name = _unescape(event.get("SUMMARY", ""))[:200]
    try:
        start, _ = _ics_day(event.get("DTSTART", ""))
    except ValueError:
        return None
    if not name:
        return None
    end = None
    try:
        last, end_whole = _ics_day(event.get("DTEND", ""))
        end = last - timedelta(days=1) if end_whole else last  # a whole-day end is the day after
    except ValueError:
        pass
    check = None
    if athletic_net:
        # Athletic.net puts the day on the team's own calendar in DTSTAMP. The start comes from the linked meet
        # page, which can still be last year's until the host sets up the new one.
        try:
            planned = _ics_day(event.get("DTSTAMP", "")[:8])[0]
        except ValueError:
            planned = start
        if (planned - start).days > 180:
            check = f"Athletic.net still links this to the {start.year} meet, so check the date"
            end = planned + (end - start) if end else None
            start = planned
    return Row(name=name, date=start, end_date=end if end and end > start else None, check=check,
               location=re.sub(r",\s*\d{5}$", "", _unescape(event.get("LOCATION", "")))[:200] or None,
               uid=event.get("UID", "").strip()[:300] or None,
               cancelled=event.get("STATUS", "").strip().upper() == "CANCELLED"
               or bool(re.search(r"\bcancell?ed\b", name, re.I)))


# ---------- A pasted schedule ----------

_MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?"
          r"|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)")
_DAY = r"(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?"
_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_DATE = re.compile(
    rf"(?<![\w/])(?:(?P<wd>{_DAY})\b[.,]?\s*)?(?:"
    rf"(?P<iso>(?P<iy>20\d\d)-(?P<im>\d\d)-(?P<id>\d\d))"
    rf"|(?P<nm>\d{{1,2}})/(?P<nd>\d{{1,2}})(?:/(?P<ny>20\d\d|\d\d))?(?:\s*[-–]\s*(?P<nm2>\d{{1,2}})/(?P<nd2>\d{{1,2}})(?:/(?P<ny2>20\d\d|\d\d))?)?"
    rf"|(?P<mon>{_MONTH})\b\.?\s*(?P<md>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)"
    rf"(?:\s*[-–]\s*(?:(?P<mon2>{_MONTH})\b\.?\s*)?(?P<md2>\d{{1,2}})(?:st|nd|rd|th)?(?!\d|:))?"
    rf"(?:,?\s*(?P<my>20\d\d))?"
    rf")(?![\w/])(?:\s*[,(]?\s*(?P<wd2>{_DAY})\b[.)]?)?", re.I)
_TIME = re.compile(r"\b\d{1,2}(?::\d\d)?\s*(?:[ap]\.?m\b\.?)(?:\s*[-–]\s*\d{1,2}(?::\d\d)?\s*(?:[ap]\.?m\b\.?))?"
                   r"|\b\d{1,2}:\d\d\b|\b(?:TBA|TBD|all day)\b", re.I)
_NOISE = re.compile(r"^(?:date|meet|meets|name|location|results?|time|schedule|calendar|entries|details|home|away|register|"
                    r"info|view|print|edit|more|official|upcoming|past|add|host|status|outdoor|indoor|season)$", re.I)


def _month(text: str) -> int:
    return _MONTHS[text[:3].lower()]


def _year2(text: str) -> int:
    return int(text) if len(text) == 4 else 2000 + int(text)


def _cells(text: str) -> list[str]:
    """The words left on a line once the date and time are out, one per column."""
    out = []
    for c in re.split(r"\t+|\s{3,}|\s+[|•·]\s+", text):
        c = re.sub(r"\s+", " ", _TIME.sub(" ", c)).strip(" ,;:|•·-–")
        if len(re.findall(r"[A-Za-z]", c)) >= 3 and not _NOISE.match(c) and not re.fullmatch(_DAY, c, re.I):
            out.append(c[:200])
    return out


def parse_schedule(text: str, today: date) -> list[Row]:
    """Meets from a copied schedule: one line per meet, or the date on its own line with the name next to it.

    A date without a year goes in the school year named by a heading ("2027 Outdoor"), else this one (from June
    on, fall dates mean the coming fall). A weekday that disagrees moves it to the neighbouring year where it fits.
    """
    # A calendar tile copies as "MAR" / "14" on two lines.
    text = re.sub(rf"(?im)^[ \t]*({_MONTH})\.?[ \t]*\r?\n[ \t]*(\d{{1,2}})[ \t]*$", r"\1 \2", text)
    heading: int | None = None
    lines: list[tuple[tuple[date, date | None] | None, list[str]]] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        m = _DATE.search(raw)
        if m is None:
            h = re.search(r"\b(20\d\d)(?:\s*[-–/]\s*(?:20)?\d\d)?\b", raw)
            if h and re.search(r"outdoor|indoor|track|cross country|\bxc\b", raw, re.I):
                ranged = h[0] != h[1]
                fall = re.search(r"cross country|\bxc\b", raw, re.I)
                heading = int(h[1]) if ranged or fall else int(h[1]) - 1
                continue
            lines.append((None, _cells(raw)))
            continue
        lines.append((_when(m, heading, today), _cells(raw[:m.start()] + "\t" + raw[m.end():])))

    dated = [i for i, (when, _) in enumerate(lines) if when]
    if not dated:
        return []
    alone = [i for i in dated if not lines[i][1]]
    # Dates on their own line: the name follows, unless nothing follows the last one.
    before = bool(alone) and alone[-1] == dated[-1] and not any(c for _, c in lines[dated[-1] + 1:])
    rows = []
    for n, i in enumerate(dated):
        (start, end), cells = lines[i]
        near: list[str] = []
        if before and not cells:
            for _, c in lines[(dated[n - 1] + 1 if n else 0):i]:
                near += c
            near = near[-2:]
        else:
            for _, c in lines[i + 1:(dated[n + 1] if n + 1 < len(dated) else i + 4)]:
                near += c
        if cells:
            # On a one-line row the lines below belong to it only as a place, and only when it has none.
            name, place = cells[0], cells[1] if len(cells) > 1 else None
        elif near:
            name, place = near[0], near[1] if len(near) > 1 else None
        else:
            continue
        rows.append(Row(name=name, date=start, end_date=end, location=place,
                        cancelled=bool(re.search(r"\bcancell?ed\b", " ".join(cells + near[:2]), re.I))))
    return rows


def _when(m: re.Match, heading: int | None, today: date) -> tuple[date, date | None] | None:
    try:
        if m["iso"]:
            return date(int(m["iy"]), int(m["im"]), int(m["id"])), None
        if m["mon"]:
            mo, d, year = _month(m["mon"]), int(m["md"]), m["my"]
            mo2, d2 = (_month(m["mon2"]) if m["mon2"] else mo), m["md2"]
        else:
            mo, d, year = int(m["nm"]), int(m["nd"]), m["ny"] or m["ny2"]
            mo2, d2 = int(m["nm2"] or mo), m["nd2"]
        if year:
            start = date(_year2(year), mo, d)
        else:
            sy = heading if heading is not None else school_year(today)
            if heading is None and today.month in (6, 7) and mo >= 8:
                sy += 1
            y = sy if mo >= 8 else sy + 1
            start = date(y, mo, d)
            weekday = m["wd"] or m["wd2"]
            if weekday and heading is None:
                want = _WEEKDAYS.index(weekday[:3].lower())
                start = next((c for c in (start, date(y + 1, mo, d), date(y - 1, mo, d)) if c.weekday() == want), start)
        end = date(start.year + (mo2 < mo), mo2, int(d2)) if d2 else None
        return start, end if end and start < end <= start + timedelta(days=14) else None
    except ValueError:  # "13/45", Feb 30, or Feb 29 in another year
        return None


# ---------- What a row is ----------

_CHAMPIONSHIP = re.compile(r"\bchampionships?\b|\bchamps?\b|\b(?:sub-?)?districts?\b|\bregionals?\b"
                           r"|\bstate (?:meet|finals?|track|qualif\w+)\b|^state$", re.I)
_NOT_A_MEET = re.compile(r"\b(?:practices?|no school|banquets?|meetings?|pictures?|photos?|fundraisers?|try-?outs?"
                         r"|spring break|time trials?|team dinner|uniforms?|awards night|clean[ -]?up|roster rule|timing services)\b", re.I)
_XC = re.compile(r"\bcross[ -]country\b|\bxc\b", re.I)
_INDOOR = re.compile(r"\bindoors?\b", re.I)


def guess(row: Row) -> dict:
    """Venue (None for cross country, which the Meets page doesn't plan) and championship, for the coach to check."""
    if _XC.search(row.name):
        venue = None
    elif _INDOOR.search(row.name) or row.date.month in (12, 1, 2):
        venue = "indoor"
    else:
        venue = None if 8 <= row.date.month <= 11 else "outdoor"
    return {"venue": venue, "championship": bool(_CHAMPIONSHIP.search(row.name)),
            "looks_like_meet": not _NOT_A_MEET.search(row.name)}


def notes_for(location: str | None, start: date, end: date | None) -> str | None:
    parts = [location] if location else []
    if end and end > start:
        parts.append(f"Runs through {end.month}/{end.day}/{end.year}")
    return ". ".join(parts) or None


def read(text: str, today: date) -> tuple[list[Row], int]:
    """The rows of an .ics file or a pasted schedule from this school year on, and how many are older."""
    rows = merge(parse_ics(text) if is_ics(text) else parse_schedule(text, today))
    if not rows:
        raise CalendarError("No meets with dates found. Copy the schedule so each meet's name and date are included.")
    recent = [r for r in rows if school_year(r.date) >= school_year(today)]
    if len(recent) > MAX_ROWS:
        raise CalendarError(f"That calendar has more than {MAX_ROWS} events this school year.")
    return recent, len(rows) - len(recent)


def key(row: Row) -> str:
    """Names a row with its values, so a row whose name, date or status changes gets a new key."""
    parts = (row.uid or "", " ".join(row.name.split()), row.date.isoformat(), str(row.cancelled))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


# ---------- Matching with meets already in the app ----------

_SPLITS = {"jv", "varsity", "frosh", "freshman", "novice", "boys", "girls"}  # words that make it another meet


def _words(name: str) -> list[str]:
    return [w for w in re.findall(r"[a-z0-9]+", name.lower().replace("'", "")) if w not in ("the", "at", "vs", "v")
            and not re.fullmatch(r"20\d\d", w)]  # "2027 Relays" is "Relays"


def similar(a: str, b: str) -> bool:
    wa, wb = _words(a), _words(b)
    marks = [{w for w in ws if w.isdigit() or w in _SPLITS} for ws in (wa, wb)]
    if not wa or not wb or marks[0] != marks[1]:
        return False
    return set(wa) <= set(wb) or set(wb) <= set(wa) or SequenceMatcher(None, " ".join(wa), " ".join(wb)).ratio() >= .7


def merge(rows: list[Row]) -> list[Row]:
    """One row per meet: a calendar may list the boys' and girls' teams' meet twice."""
    out: dict[tuple, Row] = {}
    for r in sorted(rows, key=lambda r: r.date):
        key = (r.date, " ".join(_words(r.name)) or r.name.lower())
        if key not in out:
            out[key] = r
        elif out[key].cancelled and not r.cancelled:
            out[key] = r
        elif not out[key].location and r.location:
            out[key] = replace(out[key], location=r.location)
    return list(out.values())


def changes(meet: Meet, ref: MeetCalendarRef | None, name: str, day: date) -> dict:
    """What the calendar would change on a meet: its values that are new since the last import."""
    out = {}
    if day != meet.date and (ref is None or day != ref.date):
        out["date"] = day
    if ref is not None and name != ref.name and name != meet.name and meet.name == ref.name:
        out["name"] = name
    return out


def has_results(db: Session, meet: Meet) -> bool:
    """Whether a race has been logged on the meet's day for anyone entered in it."""
    return db.scalar(select(Mark.id).join(MeetEntry, MeetEntry.athlete_id == Mark.athlete_id)
                     .where(MeetEntry.meet_id == meet.id, Mark.date == meet.date).limit(1)) is not None


def match(db: Session, team_id: int, rows: list[Row], today: date) -> list[dict]:
    meets = db.scalars(select(Meet).where(Meet.team_id == team_id).order_by(Meet.date, Meet.id)).all()
    refs = {r.meet_id: r for r in db.scalars(select(MeetCalendarRef).where(MeetCalendarRef.team_id == team_id)).all()}
    found: dict[int, tuple[Meet, bool]] = {}  # row number -> (meet, sure)
    free = {m.id: m for m in meets}

    def pair(sure: bool, test) -> None:
        for i, r in enumerate(rows):
            if i in found:
                continue
            m = next((m for m in free.values() if test(r, m)), None)
            if m is not None:
                found[i] = (m, sure)
                del free[m.id]

    pair(True, lambda r, m: r.uid and m.id in refs and refs[m.id].uid == r.uid)
    pair(True, lambda r, m: r.date == m.date and _words(r.name) == _words(m.name))
    # The name it had in the calendar, for a meet the coach renamed.
    pair(True, lambda r, m: m.id in refs and r.date == refs[m.id].date and _words(r.name) == _words(refs[m.id].name))
    pair(False, lambda r, m: r.date == m.date and similar(r.name, m.name))
    pair(False, lambda r, m: (m.date >= today and r.date >= today and _words(r.name) == _words(m.name)
                              and abs((r.date - m.date).days) <= MOVED_DAYS))
    out = []
    for i, r in enumerate(rows):
        meet, sure = found.get(i, (None, True))
        g = guess(r)
        row = {"key": key(r), "cancelled": r.cancelled, "name": r.name, "date": r.date.isoformat(), "end_date": r.end_date.isoformat() if r.end_date else None,
               "location": r.location, "uid": r.uid, "venue": g["venue"] or "outdoor",
               "championship": g["championship"], "meet": None, "changes": {}, "sure": sure, "note": r.check,
               "suggested": "add"}
        if meet is not None:
            change = changes(meet, refs.get(meet.id), r.name, r.date)
            if "date" in change and has_results(db, meet):
                del change["date"]
                row["note"] = "The calendar has a different date, but results are logged, so the date stays."
            if r.cancelled:
                change = {}
                row["note"] = "Canceled on the calendar. Delete it from its page if it's off."
            row["meet"] = {"id": meet.id, "name": meet.name, "date": meet.date.isoformat()}
            row["changes"] = {k: v.isoformat() if isinstance(v, date) else v for k, v in change.items()}
            row["suggested"] = "link"
        elif r.cancelled:
            row.update(suggested="skip", note="Canceled")
        elif not g["looks_like_meet"]:
            row.update(suggested="skip", note="Doesn't look like a meet")
        elif g["venue"] is None:
            row.update(suggested="skip", note="Cross country")
        elif r.date < today:
            row.update(suggested="skip", note="Already happened")
        elif not r.check:
            other = next((m for m in free.values() if m.date == r.date), None)
            if other is not None:
                row["note"] = f"You already have {other.name} that day"
        out.append(row)
    return out


def move_picks(db: Session, meet: Meet, new_date: date, today: date) -> None:
    """Coaches' own predictions belong to a race day, so those for this meet's entries move along with it."""
    if meet.date < today:
        return  # locked: the race day has passed
    entries = db.scalars(select(MeetEntry).where(MeetEntry.meet_id == meet.id)).all()
    for e in entries:
        rows = {p.race_date: p for p in db.scalars(select(CoachPick).where(
            CoachPick.athlete_id == e.athlete_id, CoachPick.event == e.event,
            CoachPick.race_date.in_((meet.date, new_date)))).all()}
        # Left where it is if the athlete is in the same event at another meet that day.
        shared = db.scalar(select(MeetEntry.id).join(Meet, Meet.id == MeetEntry.meet_id).where(
            MeetEntry.athlete_id == e.athlete_id, MeetEntry.event == e.event,
            Meet.date == meet.date, Meet.id != meet.id).limit(1))
        if meet.date in rows and new_date not in rows and shared is None:
            rows[meet.date].race_date = new_date


def remember(db: Session, meet: Meet, uid: str | None, name: str, day: date) -> None:
    """Keep what the calendar said about a meet, to tell its changes from the coach's own next time."""
    ref = db.get(MeetCalendarRef, meet.id)
    if ref is None:
        ref = MeetCalendarRef(meet_id=meet.id, team_id=meet.team_id)
        db.add(ref)
    ref.uid, ref.name, ref.date = uid or ref.uid, name, day
