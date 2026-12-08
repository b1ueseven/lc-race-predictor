"""Parsing and formatting of race marks.

Results arrive as text in many shapes ("52.31", "1:04.18", "1:22:59.00",
"6.45m" for field events, "DNF"). Everything inside the engine works in
plain floats: seconds for running events, metres for field events.
"""

from __future__ import annotations

import re

_TIME_RE = re.compile(r"^(?:(\d+):)?(?:(\d+):)?(\d+(?:\.\d+)?)$")
_DIST_RE = re.compile(r"^(\d+(?:\.\d+)?)\s*m?$")

# Text statuses seen in results feeds. Anything here is not a valid mark.
NON_MARK_STATUSES = {"DNF", "DNS", "DQ", "NM", "NH", "FS", "SCR", "NT", "FOUL"}


def parse_time(text: str | None) -> float | None:
    """Parse a running time into seconds.

    Accepts "ss.xx", "m:ss.xx" and "h:mm:ss.xx". Returns None for blanks
    and status codes such as DNF. Raises ValueError for anything else, so
    bad data is loud instead of silently becoming a wrong number.
    """
    if text is None:
        return None
    s = str(text).strip()
    if not s or s.upper() in NON_MARK_STATUSES:
        return None
    m = _TIME_RE.match(s)
    if not m:
        raise ValueError(f"Unrecognised time: {text!r}")
    first, second, secs = m.groups()
    if second is not None:  # h:mm:ss
        hours, minutes = int(first), int(second)
    elif first is not None:  # m:ss
        hours, minutes = 0, int(first)
    else:
        hours, minutes = 0, 0
    value = hours * 3600 + minutes * 60 + float(secs)
    if value <= 0:
        raise ValueError(f"Time must be positive: {text!r}")
    return value


def parse_distance(text: str | None) -> float | None:
    """Parse a field-event mark like "6.45m" (or bare "6.45") into metres."""
    if text is None:
        return None
    s = str(text).strip()
    if not s or s.upper() in NON_MARK_STATUSES:
        return None
    m = _DIST_RE.match(s)
    if not m:
        raise ValueError(f"Unrecognised distance: {text!r}")
    return float(m.group(1))


def format_time(seconds: float) -> str:
    """Format seconds as a track time: 52.31, 1:04.18, 1:22:59.00."""
    if seconds < 60:
        return f"{seconds:.2f}"
    minutes, secs = divmod(seconds, 60)
    if minutes < 60:
        return f"{int(minutes)}:{secs:05.2f}"
    hours, minutes = divmod(int(minutes), 60)
    return f"{hours}:{minutes:02d}:{secs:05.2f}"
