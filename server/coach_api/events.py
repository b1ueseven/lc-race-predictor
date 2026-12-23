"""Running events coaches can log, and parsing of event names from spreadsheets."""

from __future__ import annotations

import re

# code -> (display name, distance in metres, group)
EVENTS = {
    "55m": ("55m", 55, "sprint"),
    "60m": ("60m", 60, "sprint"),
    "100m": ("100m", 100, "sprint"),
    "200m": ("200m", 200, "sprint"),
    "300m": ("300m", 300, "sprint"),
    "400m": ("400m", 400, "sprint"),
    "500m": ("500m", 500, "middle"),
    "600m": ("600m", 600, "middle"),
    "800m": ("800m", 800, "middle"),
    "1000m": ("1000m", 1000, "middle"),
    "1500m": ("1500m", 1500, "middle"),
    "1600m": ("1600m", 1600, "middle"),
    "mile": ("Mile", 1609.344, "middle"),
    "3000m": ("3000m", 3000, "distance"),
    "3200m": ("3200m", 3200, "distance"),
    "2mile": ("2 Mile", 3218.688, "distance"),
    "5000m": ("5000m", 5000, "distance"),
    "6000m": ("6000m", 6000, "distance"),
    "8000m": ("8000m", 8000, "distance"),
    "10000m": ("10000m", 10000, "distance"),
    "55mH": ("55m Hurdles", 55, "hurdles"),
    "60mH": ("60m Hurdles", 60, "hurdles"),
    "100mH": ("100m Hurdles", 100, "hurdles"),
    "110mH": ("110m Hurdles", 110, "hurdles"),
    "300mH": ("300m Hurdles", 300, "hurdles"),
    "400mH": ("400m Hurdles", 400, "hurdles"),
    "2000mSC": ("2000m Steeplechase", 2000, "distance"),
    "3000mSC": ("3000m Steeplechase", 3000, "distance"),
}
VENUES = ("outdoor", "indoor", "xc")
KINDS = ("race", "relay_split")
# Events a relay split can be logged in (the leg distance).
RELAY_LEGS = ("100m", "200m", "400m", "800m", "1600m")
XC_EVENTS = ("5000m", "6000m", "8000m")

_ALIASES = {"mile": "mile", "1 mile": "mile", "1mile": "mile", "2 mile": "2mile", "2mile": "2mile",
            "two mile": "2mile", "5k": "5000m", "6k": "6000m", "8k": "8000m", "3k": "3000m",
            "10k": "10000m", "1500": "1500m", "1600": "1600m"}


def event_name(code: str) -> str:
    return EVENTS[code][0] if code in EVENTS else code


# About the world record in each event (seconds), only to catch typing slips such as 2.05 for 2:05.
_RECORD = {
    "55m": 5.99, "60m": 6.34, "100m": 9.58, "200m": 19.19, "300m": 30.69, "400m": 43.03, "500m": 57.0,
    "600m": 72.8, "800m": 100.9, "1000m": 131.9, "1500m": 206.0, "1600m": 222.0, "mile": 223.1, "3000m": 437.5,
    "3200m": 470.0, "2mile": 474.0, "5000m": 755.0, "6000m": 920.0, "8000m": 1260.0, "10000m": 1571.0,
    "55mH": 6.89, "60mH": 7.27, "100mH": 12.12, "110mH": 12.80, "300mH": 33.05, "400mH": 45.94,
    "2000mSC": 310.0, "3000mSC": 472.0,
}


def time_problem(event: str, seconds: float, relay: bool = False) -> str | None:
    """Why this can't be a real time in the event, or None. Deliberately loose: only impossible times fail.

    Relay legs start running, so they get more room than a record from the blocks; so do short
    cross country courses.
    """
    record = _RECORD.get(event)
    if record is None:
        return None
    if seconds < record * (0.85 if relay else 0.93):
        hint = " Use a colon for minutes, like 2:05.40." if record >= 60 else ""
        return f"{seconds:.2f} seconds is faster than anyone has run the {event_name(event)}.{hint}"
    if seconds > record * 6:
        return f"That time is too slow for the {event_name(event)}. Check the decimal point or colon."
    return None


def parse_event(text) -> tuple[str, bool]:
    """Parse "400", "400m", "400 Meters", "4x400 split", "300 Hurdles", "Mile".

    Returns (event code, is_relay_split). Raises ValueError when unknown.
    """
    if text is None:
        raise ValueError("Missing event")
    s = str(text).strip().lower()
    relay = bool(re.search(r"\b4\s*x\s*\d+", s)) or "split" in s or "relay" in s
    if relay:
        m = re.search(r"4\s*x\s*(\d+)", s)
        leg = f"{m.group(1)}m" if m else None
        if leg is None:
            m = re.search(r"(\d+)", s)
            leg = f"{m.group(1)}m" if m else None
        if leg in RELAY_LEGS:
            return leg, True
        raise ValueError(f"Unrecognised relay split: {text!r}")
    s = s.replace("meters", "").replace("meter", "").replace("metres", "").strip()
    if s in _ALIASES:
        return _ALIASES[s], False
    hurdles = "hurdle" in s or re.search(r"\d+\s*m?h\b", s)
    steeple = "steeple" in s or s.endswith("sc")
    m = re.search(r"(\d+(?:\.\d+)?)\s*(k|m)?", s)
    if not m:
        raise ValueError(f"Unrecognised event: {text!r}")
    dist = float(m.group(1)) * (1000 if m.group(2) == "k" else 1)
    code = f"{int(dist)}m" + ("H" if hurdles else "SC" if steeple else "")
    if code in EVENTS:
        return code, False
    raise ValueError(f"Unrecognised event: {text!r}")
